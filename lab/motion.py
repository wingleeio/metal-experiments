#!/usr/bin/env python3
"""Separate sampling error from loss. Never replace the all-step score."""

import csv, gzip, json
from pathlib import Path
from score import displacement, sha
from analyze import arg, write_table
from argparse import ArgumentParser


def decompose(folder, write=True):
    runs = []
    for path in sorted(folder.glob("*-*.json")):
        m = json.loads(path.read_text())
        args = m["args"]
        if "--wave" in args or arg(args, "--input", "clock") != "tape":
            continue
        hz = m["hz"]
        step = float(arg(args, "--speed", 6000)) / hz
        raw = path.with_suffix(".csv.gz")
        assert sha(raw) == m["trace_sha256"]
        with gzip.open(raw, "rt") as f:
            shown = [
                {k: float(v) for k, v in r.items()}
                for r in csv.DictReader(f)
                if r["measured"] == "1" and float(r["actual"]) > 0
            ]
        out = dict(
            trial=m["trial"],
            label=m["label"],
            all_pairs=0,
            all_bad=0,
            shown_adjacent=0,
            shown_adjacent_bad=0,
            both_adjacent=0,
            both_adjacent_bad=0,
        )
        for a, b in zip(shown, shown[1:]):
            error = abs(displacement(b["offset"], a["offset"]) - step) > 1.00001
            out["all_pairs"] += 1
            out["all_bad"] += int(error)
            if abs((b["actual"] - a["actual"]) * hz - 1) >= 0.2:
                continue
            out["shown_adjacent"] += 1
            out["shown_adjacent_bad"] += int(error)
            if abs((b["target"] - a["target"]) * hz - 1) >= 0.2:
                continue
            out["both_adjacent"] += 1
            out["both_adjacent_bad"] += int(error)
        runs.append(out)
    reports = []
    for label in sorted({r["label"] for r in runs}):
        group = [r for r in runs if r["label"] == label]
        reports.append(
            {
                "label": label,
                **{k: sum(r[k] for r in group) for k in group[0] if k not in ("label", "trial")},
            }
        )
    if write and reports:
        write_table(folder / "motion.csv", reports)
    return reports


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    for r in decompose(p.parse_args().folder):
        print(
            r["label"],
            r["both_adjacent_bad"],
            "/",
            r["both_adjacent"],
            "sampling errors,",
            r["all_bad"],
            "/",
            r["all_pairs"],
            "all errors",
        )
