#!/usr/bin/env python3
"""Where do failures occur? Do all comparisons within the same trial."""

import argparse
from bisect import bisect_right
import csv, gzip, json
from pathlib import Path
from statistics import median
from score import sha
from analyze import write_table


def load(folder):
    env = json.loads((folder / "environment.json").read_text())
    assert sha(folder / "energy.csv") == env["energy_sha256"]
    with (folder / "energy.csv").open() as f:
        windows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
    for log in sorted(folder.glob("*-*.json")):
        meta = json.loads(log.read_text())
        trace = log.with_suffix(".csv.gz")
        assert sha(trace) == meta["trace_sha256"]
        with gzip.open(trace, "rt") as f:
            calls = [
                {k: float(v) for k, v in r.items()} for r in csv.DictReader(f) if r["measured"] == "1"
            ]
        subset = [w for w in windows if meta["start"] <= w["start"] and w["end"] <= meta["end"]]
        yield meta, calls, subset


def inspect(folder, write=True):
    trials = []
    bins = []
    for meta, calls, raw in load(folder):
        starts = [w["start"] for w in raw]
        data = [
            dict(
                trial=meta["trial"],
                label=meta["label"],
                start=w["start"],
                end=w["end"],
                gpu_mw=w["gpu_mj"] / (w["end"] - w["start"]),
                calls=0,
                zero=0,
                late_phase=0,
            )
            for w in raw
        ]
        for r in calls:
            i = bisect_right(starts, r["callback"]) - 1
            if i >= 0 and r["callback"] < raw[i]["end"]:
                b = data[i]
                b["calls"] += 1
                b["zero"] += int(bool(r["shown"]) and r["actual"] == 0)
                b["late_phase"] += int(r["target"] > 0 and r["actual"] > r["target"] + 0.5 / meta["hz"])
        bins.extend(data)
        if not calls:
            continue
        ordered = sorted((w for w in data if w["calls"]), key=lambda w: w["gpu_mw"])
        k = len(ordered) // 2
        if not k:
            continue
        result = dict(trial=meta["trial"], label=meta["label"], busy=meta["machine_busy_pct"])
        for dec, block in [("low", ordered[:k]), ("high", ordered[-k:])]:
            n = sum(r["calls"] for r in block)
            result[dec + "_calls"] = n
            result[dec + "_mw"] = median(r["gpu_mw"] for r in block)
            for key in ["zero", "late_phase"]:
                amount = sum(r[key] for r in block)
                result[dec + "_" + key] = amount
                result[dec + "_" + key + "_pct"] = 100 * amount / n
        lost = [(i, x) for i, x in enumerate(calls) if x["shown"] and x["actual"] == 0]
        before = [(calls[i - 1], x) for i, x in lost if i > 0]
        result.update(
            lost=len(lost),
            preceding=len(before),
            previous_late=sum(
                a["target"] > 0 and a["actual"] > a["target"] + 0.5 / meta["hz"] for a, b in before
            ),
            knew_before=sum(0 < a["feedback"] <= b["decision"] for a, b in before),
            present_return_late=sum(r["present_end"] >= r["deadline"] > 0 for i, r in lost),
            gpu_late=sum(r["gpu_end"] >= r["target"] > 0 for i, r in lost),
            smallest_present_margin_ms=min(
                (1000 * (r["deadline"] - r["present_end"]) for i, r in lost if r["deadline"] > 0),
                default=None,
            ),
            smallest_gpu_margin_ms=min(
                (1000 * (r["target"] - r["gpu_end"]) for i, r in lost if r["target"] > 0), default=None
            ),
        )
        trials.append(result)
    if write:
        write_table(folder / "bins.csv", bins)
        write_table(folder / "diagnosis.csv", trials)
    return bins, trials


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    bins, trials = inspect(args.folder)
    print(
        {
            k: sum(x[k] for x in trials)
            for k in [
                "lost",
                "preceding",
                "previous_late",
                "knew_before",
                "present_return_late",
                "gpu_late",
            ]
        }
    )
    for k in ["low", "high"]:
        print(
            k,
            "half",
            sum(x[k + "_zero"] for x in trials),
            "zero out of",
            sum(x[k + "_calls"] for x in trials),
        )
    print(
        "Higher zero rate in higher power half",
        sum(x["high_zero_pct"] > x["low_zero_pct"] for x in trials),
        "of",
        len(trials),
    )
