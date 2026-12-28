#!/usr/bin/env python3
"""Check deadlines and motion on both sides of dropped drawables in the soak runs."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median

SOAK = Path(__file__).resolve().parents[1] / "results" / "soak"
PERIOD = 3072  # Integer physical pixels in the synthetic cyclic list.


def read_trial(path):
    meta = json.loads(path.read_text())
    compressed = path.with_suffix(".csv.gz")
    if hashlib.sha256(compressed.read_bytes()).hexdigest() != meta["trace_sha256"]:
        raise ValueError(f"Invalid trace digest for {path.name}")
    with gzip.open(compressed, "rt") as f:
        rows = [
            {key: float(value) for key, value in row.items()}
            for row in csv.DictReader(f) if row["measured"] == "1"
        ]
    if len(rows) != meta["submitted"] or not all(
        r["commit"] and r["called"] and r["completed"] and r["shown"]
        and r["present_end"] > 0 and r["gpu_end"] > 0 and r["feedback"] > 0
        and r["deadline"] > 0 and r["target"] > 0
        for r in rows
    ):
        raise ValueError("This diagnostic requires complete, directly timed submissions")
    return rows, meta["hz"]


def summarize(trials):
    # Keep adjacency strictly inside each measured process window.
    dropped = []
    pairs = late_predecessors = feedback_ready = 0
    isolated = 0
    steps = []
    for rows, hz in trials:
        for i, row in enumerate(rows):
            if row["actual"] != 0:
                continue
            dropped.append(row)
            if i == 0:
                continue
            prev = rows[i - 1]
            pairs += 1
            late_predecessors += prev["actual"] > prev["target"] + 0.5 / hz
            feedback_ready += prev["feedback"] <= row["decision"]
            if i + 1 == len(rows) or prev["actual"] <= 0:
                continue
            following = rows[i + 1]
            if following["actual"] <= 0:
                continue
            isolated += 1
            if abs((following["actual"] - prev["actual"]) * hz - 1) < 0.2:
                delta = following["offset"] - prev["offset"]
                steps.append((delta + PERIOD / 2) % PERIOD - PERIOD / 2)
    if not dropped:
        return "No zero-time reports.\n"
    cpu = min(r["deadline"] - r["present_end"] for r in dropped) * 1000
    gpu = min(r["target"] - r["gpu_end"] for r in dropped) * 1000
    lines = [
        f"Zero-time drawable reports: {len(dropped)}",
        f"Minimum present-return margin before deadline: {cpu:.3f} ms",
        f"Minimum GPU-end margin before predicted display: {gpu:.3f} ms",
        f"Previous submission shown over half a period late: {late_predecessors}/{pairs}",
        f"Previous feedback available at admission: {feedback_ready}/{pairs}",
        f"Isolated zero bracketed by one reported interval: {len(steps)}/{isolated}",
    ]
    if steps:
        lines.append(f"Median displacement across those one-interval pairs: {median(steps):g} px")
    return "\n".join(lines) + "\n"


def report():
    paths = sorted(SOAK.glob("*-*.json"))
    if len(paths) != 6:
        raise ValueError("Expected the six published soak trials")
    return summarize(read_trial(p) for p in paths)


if __name__ == "__main__":
    print(report(), end="")
