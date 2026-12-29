"""Recompute retained, same-image and full-workload measurements from the private texture trials."""

from __future__ import annotations
import argparse
import csv
import gzip
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.original import run
from surface.tile.rank import checked_sources
from surface.compact.report import trial, meter, METRICS
from surface.tile.search import sha, digest
from analyze import write_table

FIELDS = (
    "count",
    "target_bytes",
    "cpu_ms_per_1000",
    "gpu_ms_per_1000",
    "gpu_over_500us",
    "submit_over_300us",
    *METRICS,
)


def tables(rows):
    groups = {k: [r for r in rows if r["arm"] == k] for k in run.ARM}
    summaries = []
    paired = []
    for arm, items in groups.items():
        assert [r["block"] for r in items] == list(range(1, 9))
        line = dict(arm=arm, blocks=8, code=items[0]["code"], shape=items[0]["shape"])
        for field in items[0]:
            if field in line or field in ("index", "block", "scene", "path", "trial"):
                continue
            vals = [r[field] for r in items]
            if field in ("count", "target_bytes", "resource_bytes", "table_bytes"):
                assert len(set(vals)) == 1
            aggregate = (
                sum
                if field
                in (
                    "late_1ms",
                    "late_period",
                    "gpu_after_period",
                    "waited",
                    "gpu_over_500us",
                    "submit_over_300us",
                )
                else median
            )
            line[field] = aggregate(vals) if None not in vals else None
        summaries.append(line)
    for ref, candidate in ("AB", "AC", "AD", "CD", "BD"):
        assert sum(a["index"] < b["index"] for a, b in zip(groups[ref], groups[candidate])) == 4
        for key in FIELDS:
            baseline = [r[key] for r in groups[ref]]
            other = [r[key] for r in groups[candidate]]
            if None in baseline + other:
                continue
            delta = [b - a for a, b in zip(baseline, other)]
            paired.append(
                dict(
                    reference=ref,
                    target=candidate,
                    metric=key,
                    pairs=8,
                    lower=sum(x < 0 for x in delta),
                    higher=sum(x > 0 for x in delta),
                    median_delta=median(delta),
                    paired_pct=median(100 * x / a for x, a in zip(delta, baseline))
                    if min(baseline) > 0
                    else None,
                    **{f"delta_{i}": v for i, v in enumerate(delta, 1)},
                )
            )
    return {"summary.csv": summaries, "changes.csv": paired, "trials.csv": rows}


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable Python assertions.")
    info = json.loads((folder / "environment.json").read_text())
    checked_sources(info["source"], run.FILES)
    assert info["arms"] == {k: list(v) for k, v in run.ARM.items()} and info["order"] == [
        list(v) for v in run.plan()
    ]
    assert not info["meter_status"] and info["meter_sha256"] == sha(folder / "energy.csv")
    tapes = run.sequences()
    assert info["positions"] == {arm: digest(run.encode(t)) for arm, t in tapes.items()}
    assert info["images"] == run.validation(folder, tapes)
    raw = meter(folder)
    rows = []
    end = 0
    for index, (block, arm) in enumerate(run.plan(), 1):
        name = f"{arm}-{block}"
        code, shape = run.ARM[arm]
        meta = json.loads((folder / (name + ".json")).read_text())
        assert (meta["arm"], meta["shape"]) == (arm, shape)
        t = trial(folder, index, (block, "cards", code), raw, end, name=name, schedule=tapes[arm])
        end = meta["end"]
        with gzip.open(folder / (name + ".csv.gz"), "rt") as f:
            calls = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        cpu = [(r["returned"] - r["begin"]) * 1.0e6 for r in calls]
        gpu = [(r["gpu_end"] - r["gpu_start"]) * 1.0e6 for r in calls]
        t.update(
            arm=arm,
            shape=shape,
            cpu_ms_per_1000=t["cpu_ms"] * 1000 / t["count"],
            gpu_ms_per_1000=t["gpu_ms"] * 1000 / t["count"],
            submit_over_300us=sum(v >= 300 for v in cpu),
            gpu_over_500us=sum(v >= 500 for v in gpu),
            submit_median_us=median(cpu),
            gpu_median_us=median(gpu),
        )
        rows.append(t)
    assert len(rows) == 32
    with TemporaryDirectory() as d:
        for label, values in tables(rows).items():
            out = Path(d) / label
            write_table(out, values)
            if write:
                (folder / label).write_bytes(out.read_bytes())
            else:
                assert (folder / label).read_bytes() == out.read_bytes(), label
    return dict(
        runs=len(rows),
        submissions=sum(r["count"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=run.HERE / "data")
    parser.add_argument("--write", action="store_true")
    a = parser.parse_args()
    print(json.dumps(verify(a.folder, a.write), sort_keys=True))
