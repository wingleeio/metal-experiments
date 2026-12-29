"""Verify every manual update, handoff and compositor command in the timed study."""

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
from surface.center import report as base
from surface.relay import run, packets


def activity(folder, block, k, tape):
    with gzip.open(folder / f"{k}-{block}.csv.gz", "rt") as f:
        frames = list(csv.DictReader(f))
    assert len(frames) == len(tape[1])
    updates = []
    installs = []
    for row, (_, _, (ident, *rest), expected) in zip(frames, tape[1]):
        assert int(row["accepted"]) == ident and int(row["action"]) == expected
        elapsed = (float(row["layer"]) - float(row["producer"])) * 1.0e6
        if expected:
            updates.append(elapsed)
            if expected == 2:
                assert k == "H"
                installs.append(elapsed)
    assert updates and bool(installs) == (k == "H")
    return dict(
        updates=len(updates),
        installations=len(installs),
        update_ms=sum(updates) * 0.001,
        update_p99_us=base.quantile(updates, 0.99),
        install_ms=sum(installs) * 0.001,
    )


def tables(rows):
    a, b = ([r for r in rows if r["arm"] == k] for k in run.ARMS)
    assert len(a) == len(b) == 8
    assert sum(x["index"] < y["index"] for x, y in zip(a, b)) == 4
    summaries = []
    for items in (a, b):
        line = dict(arm=items[0]["arm"], blocks=len(items))
        for key in items[0]:
            if key in line or key in ("phase", "index", "block"):
                continue
            values = [r[key] for r in items]
            if key in base.FIXED or key in ("updates", "installations"):
                assert len(set(values)) == 1
            line[key] = (sum if key in base.SUMS else median)(values) if None not in values else None
        summaries.append(line)
    changes = []
    for key in (*base.METRICS, "updates", "installations", "update_ms", "update_p99_us", "install_ms"):
        x, y = ([r[key] for r in g] for g in (a, b))
        if None in x + y:
            continue
        diffs = [n - m for m, n in zip(x, y)]
        changes.append(
            dict(
                reference="B",
                target="H",
                metric=key,
                pairs=len(x),
                lower=sum(d < 0 for d in diffs),
                higher=sum(d > 0 for d in diffs),
                median_delta=median(diffs),
                paired_pct=median(100 * d / m for d, m in zip(diffs, x)) if min(x) > 0 else None,
                **{f"delta_{i}": d for i, d in enumerate(diffs, 1)},
            )
        )
    return {"trials.csv": rows, "summary.csv": summaries, "changes.csv": changes}


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    base.checked_sources(meta["source"], run.FILES)
    assert meta["order"] == [list(r) for r in run.schedule()]
    assert not meta["meter_status"] and meta["meter_sha256"] == run.sha(folder / "energy.csv")
    tapes = run.inputs()
    assert meta["positions"] == {k: run.digest(run.encode(t)) for k, t in tapes.items()}
    images = run.verify_images(folder, tapes)
    assert meta["images"] == images
    positions = {k: packets.simple(t) for k, t in tapes.items()}
    raw = base.meter(folder)
    end = 0
    rows = []
    for index, (block, k, phase) in enumerate(run.schedule(), 1):
        row, end = base.trial(folder, index, block, k, phase, positions, raw, images, end, phases=8)
        row.update(activity(folder, block, k, tapes[k]))
        rows.append(row)
    out = tables(rows)
    with TemporaryDirectory() as d:
        for name, values in out.items():
            temp = Path(d) / name
            base.write_table(temp, values)
            if write:
                (folder / name).write_bytes(temp.read_bytes())
            else:
                assert (folder / name).read_bytes() == temp.read_bytes(), name
    print(
        len(rows),
        "trials",
        sum(r["frames"] for r in rows),
        "images",
        sum(r["updates"] for r in rows),
        "layer transactions",
    )
    for r in out["changes.csv"]:
        if r["metric"] in (
            "cpu_ms",
            "gpu_ms",
            "process_mj",
            "gpu_mw",
            "end_mib",
            "instructions",
            "updates",
            "layer_ms",
            "update_p99_us",
        ):
            print(r["metric"], round(r["paired_pct"], 2), r["lower"], "lower")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=packets.HERE / "data")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    verify(a.folder, a.write)
