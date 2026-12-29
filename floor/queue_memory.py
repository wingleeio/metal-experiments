#!/usr/bin/env python3
"""Summarize fresh-process memory recordings from context.sh --direct."""

import argparse
import csv
from pathlib import Path

from deltas import paired
from work import write_table

ORDER = (
    ("linear", "map", "map4", "linear4"),
    ("map", "linear4", "linear", "map4"),
    ("linear4", "map4", "map", "linear"),
    ("map4", "linear", "linear4", "map"),
)
STEPS = ("device", "ready", "first", "warm", "released")


def summarize(rows):
    observed = [(int(r["trial"]), r["path"], r["step"]) for r in rows]
    expected = [
        (i, path, stage) for i, order in enumerate(ORDER, 1) for path in order for stage in STEPS
    ]
    if observed != expected:
        raise ValueError("Expected the complete four-order context.sh --direct schedule")
    if any(int(r["thermal"]) >= 2 or int(r["phys"]) <= 0 for r in rows):
        raise ValueError("Thermal state or process footprint failed the recording check")
    changes = []
    for suffix in ("", "4"):
        for stage in STEPS:
            values = [
                dict(
                    path=r["path"],
                    round=int(r["trial"]),
                    **{field: int(r[field]) / 2**20 for field in ("phys", "graphics", "metal")},
                )
                for r in rows
                if r["step"] == stage
            ]
            for pair in paired(
                values, "linear" + suffix, "map" + suffix, "path", ["phys", "graphics", "metal"]
            ):
                changes.append({"stage": stage, **pair})
    return changes


def read(path):
    with path.open() as f:
        return summarize(list(csv.DictReader(f)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--save", type=Path, help="write paired results in MiB")
    args = parser.parse_args()
    rows = read(args.file)
    if args.save:
        write_table(args.save, rows)
    print("Process footprint in MiB. Paths are medians. Changes use matched trials.")
    for r in rows:
        if r["metric"] == "phys":
            print(
                f"{r['reference']:7} vs {r['candidate']:4} {r['stage']:8} "
                f"{r['baseline']:7.2f} -> {r['treatment']:7.2f}  "
                f"{r['delta']:+7.2f}  {r['lower']}/{r['pairs']} lower"
            )
