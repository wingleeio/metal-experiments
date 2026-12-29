"""Stress an independent document producer and measure motion inside each real stall."""

import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from surface import bench, report
from analyze import positive, write_table

DELAYS = (0, 5, 10, 20, 50)


def plan(index=1, rounds=2):
    spec = bench.plan("clock", index, False, 120, rounds)
    spec["cases"] = {}
    spec["seed"] += 931
    spec["base"] += " --document worker --doc-hz 10 --driver split --metal4 --filter extend"
    for ms in DELAYS:
        for name, mode in [("linear", "glide-linear"), ("colors", "glide-map")]:
            spec["cases"][f"{name}{ms}"] = f"--mode {mode} --stall {ms}"
    return spec


def score(meta, frames):
    spans = meta["producer_times"]
    assert meta["published"] == len(spans) > 0 and not meta["producer_skips"]
    assert all(i == j and start <= awake <= end for j, (i, start, awake, end) in enumerate(spans, 1))
    assert all(a[3] <= b[1] for a, b in zip(spans, spans[1:]))
    assert all(
        0 <= t["generation"] <= len(spans)
        and (t["generation"] == 0 or spans[int(t["generation"]) - 1][3] <= t["sampled"])
        for t in frames
        if t["commit"]
    )
    name = meta["label"]
    ms = int(meta["args"][meta["args"].index("--stall") + 1])
    assert name in ("linear" + str(ms), "colors" + str(ms))
    assert meta["recolors"] == (len(spans) if name.startswith("colors") else 0)
    submissions = [f for f in frames if f["measured"] and f["commit"]]
    shown = positive(submissions)
    rows = []
    for gen, start, woke, end in spans:
        if start < meta["start"] or end >= meta["end"]:
            continue
        assert (woke - start) * 1000 >= ms - 0.005
        # The sample and commit both occurred inside the sleep. Its
        # presentation acknowledgement may arrive several periods later.
        inside = [t for t in submissions if start <= t["sampled"] and t["commit"] < woke]
        movement = positive(inside)
        assert all(t["generation"] < gen for t in inside)
        actual = [r for r in shown if start <= r["actual"] < woke]
        steps = [
            (b["visual_offset"] - a["visual_offset"]) % 3072 for a, b in zip(movement, movement[1:])
        ]
        rows.append(
            dict(
                trial=meta["trial"],
                label=name,
                iteration=meta["iteration"],
                gen=gen,
                stall=ms,
                observed_ms=(woke - start) * 1000,
                prepare_us=(end - woke) * 1e6,
                submissions=len(inside),
                positive=len(movement),
                distinct=len({t["visual_offset"] for t in movement}),
                visible_during=len(actual),
                moved=sum(0 < d < 1536 for d in steps),
                bad_steps=sum(abs(d - 1375 / 120) > 1 + 1 / 65536 for d in steps),
            )
        )
    return rows


def supplemental(folder, results):
    details = []
    totals = []
    by_label = defaultdict(list)
    for t in results["trials.csv"]:
        trial = t["trial"]
        meta = json.loads((folder / (trial + ".json")).read_text())
        with gzip.open(folder / (trial + ".csv.gz"), "rt") as stream:
            frames = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(stream)]
        rows = score(meta, frames)
        details += rows
        by_label[meta["label"]].extend(rows)
    for name, rows in by_label.items():
        vals = [r["positive"] for r in rows]
        totals.append(
            dict(
                label=name,
                stall=rows[0]["stall"],
                samples=len(rows),
                median_ms=median(r["observed_ms"] for r in rows),
                max_ms=max(r["observed_ms"] for r in rows),
                prepare_us=median(r["prepare_us"] for r in rows),
                worst_prepare_us=max(r["prepare_us"] for r in rows),
                at_least_one=sum(x >= 1 for x in vals),
                at_least_two=sum(r["distinct"] >= 2 for r in rows),
                min_positive=min(vals),
                positive=sum(vals),
                submissions=sum(r["submissions"] for r in rows),
                visible_during=sum(r["visible_during"] for r in rows),
                moved=sum(r["moved"] for r in rows),
                bad_steps=sum(r["bad_steps"] for r in rows),
            )
        )
    return {"spans.csv": details, "during.csv": sorted(totals, key=lambda r: (r["stall"], r["label"]))}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=int, default=1)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--report", action="store_true")
    a = p.parse_args()
    if not a.report:
        bench.screen("clock", a.folder.resolve(), plan(a.screen, a.rounds))
    results = report.reconstruct(a.folder)
    results.update(supplemental(a.folder, results))
    for filename, rows in results.items():
        write_table(a.folder / filename, rows)
