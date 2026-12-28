#!/usr/bin/env python3
"""Audit the sparse coast fixture using actual displayed positions. No idle denominator."""

import csv
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path
import sys
from score import displacement, q, sha
from analyze import positive, write_table


def coast_trial(meta, trace):
    epoch = meta["epoch"]
    # Each complete two-second leg has 1.5 s of input followed by 0.5 s at rest.
    # Bound the window by callback time, as in the frame log. A late display
    # stays in its original window. Include the predecessor for the first step.
    start, end = meta["start"] - epoch, meta["end"] - epoch
    groups = []
    flick = "--input" in meta["args"] and meta["args"][meta["args"].index("--input") + 1] == "flick"
    if flick:
        assert all(
            (r["event_flags"] and r["input"] > epoch)
            for r in trace
            if r["commit"] and r["measured"] and r["sampled"] - epoch >= 0.20
        )
    for k in range(math.floor(start / 2), math.ceil(end / 2)):
        begin = epoch + 2 * k
        if begin + 0.8 < meta["start"] or begin + 1.8 > meta["end"]:
            continue
        direction = -1 if k % 2 else 1
        dest = 0 if k % 2 else (105 * meta["scale"] if flick else 480)
        submitted = [
            r for r in trace if r["commit"] and r["measured"] and begin <= r["callback"] < begin + 2
        ]
        tail = [r for r in submitted if begin + 0.80 <= r["callback"] < begin + 1.80]
        shown = positive(tail)
        prev = positive([r for r in submitted if r["callback"] < begin + 0.80])
        seq = prev[-1:] + shown
        steps = [
            direction * displacement(b["visual_offset"], a["visual_offset"])
            for a, b in zip(seq, seq[1:])
        ]
        gaps = [1000 * (b["actual"] - a["actual"]) for a, b in zip(seq, seq[1:])]
        lag = [direction * displacement(r["source_offset"], r["visual_offset"]) for r in shown]
        arrived = [r for r in shown if r["source_offset"] == dest and r["visual_offset"] == dest]
        assert all(int(r["event_flags"]) & 1 for r in tail)
        # A movement separated from its successor by >1.5 nominal display
        # intervals contributes a transition through rest. This model is
        # conditional on a fixed refresh period. Keep all positive reports,
        # including the jumps that followed a reported presentation gap.
        profile = [0.0]
        pauses = 0
        for d, t in zip(steps, gaps):
            if t > 1500 / meta["hz"]:
                profile.append(0.0)
                pauses += 1
            profile.append(d)
        profile.append(0.0)
        travel = sum(map(abs, steps))
        variation = sum(abs(a - b) for a, b in zip(profile, profile[1:]))
        direct = [
            r
            for r in positive(submitted)
            if int(r["event_flags"]) & 2 and not int(r["event_flags"]) & 1
        ]
        if flick:
            assert abs(dest - round(dest)) < 1e-5
            assert all(r["event_flags"] in (2, 3, 7, 10) for r in submitted)
            assert all(r["source_offset"] == r["visual_offset"] for r in direct)
        exact_feedback = [r for r in arrived if int(r["event_flags"]) & 4] if flick else arrived
        groups.append(
            dict(
                trial=meta["trial"],
                label=meta["label"],
                leg=k,
                direction=direction,
                pattern=("irregular" if (k // 2) % 2 else "regular") if flick else "exponential",
                direct=len(direct),
                direct_lag_px=max(
                    (abs(displacement(r["visual_offset"], r["source_offset"])) for r in direct),
                    default=None,
                ),
                pauses=pauses,
                travel=travel,
                variation_per_px=variation / travel if travel else None,
                end_packet_shown=int(bool(exact_feedback)) if flick else None,
                submitted=len(tail),
                positive=len(shown),
                zero=sum(r["shown"] and r["actual"] == 0 for r in tail),
                unknown=sum(not r["shown"] for r in tail),
                predecessor=bool(prev),
                fractional=sum(
                    abs(r["visual_offset"] - round(r["visual_offset"])) > 1 / 65536 for r in shown
                ),
                moving=sum(d > 1 / 65536 for d in steps),
                repeated=sum(abs(d) <= 1 / 65536 for d in steps),
                reversed=sum(d < -1 / 65536 for d in steps),
                over_one=sum(abs(d) > 1 for d in steps),
                step_p95_px=q([abs(d) for d in steps], 95),
                step_max_px=max(map(abs, steps), default=None),
                max_gap_ms=max(gaps, default=None),
                time_reversals=sum(t <= 0 for t in gaps),
                lag_max_px=max(lag, default=None),
                overshoot=sum(d < -1 / 65536 for d in lag),
                at_destination=int(bool(arrived) and arrived[-1] is shown[-1]),
                stop_ms=(arrived[0]["actual"] - arrived[0]["input"]) * 1000 if arrived else None,
            )
        )
    return groups


def evaluate(folder, write=True):
    groups = []
    for meta_path in sorted(folder.glob("*-*.json")):
        meta = json.loads(meta_path.read_text())
        path = meta_path.with_suffix(".csv.gz")
        assert sha(path) == meta["trace_sha256"]
        with gzip.open(path, "rt") as f:
            trace = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        groups.extend(coast_trial(meta, trace))
    if not groups:
        raise ValueError("No complete coast legs")
    if write:
        write_table(folder / "coast.csv", groups)
    return groups


def describe(rows):
    bins = defaultdict(list)
    for r in rows:
        bins[r["label"]].append(r)
    for label, group in bins.items():

        def total(name):
            return sum(r[name] for r in group)

        def worst(name):
            values = [r[name] for r in group if r[name] is not None]
            return round(max(values), 3) if values else None

        print(
            label,
            len(group),
            "legs",
            total("positive"),
            "shown",
            total("zero"),
            "zero",
            total("unknown"),
            "unknown",
            total("moving"),
            "moving",
            total("reversed"),
            "reverse",
            total("time_reversals"),
            "out of order",
            total("over_one"),
            "steps > 1 px, max",
            worst("step_max_px"),
            "px, max gap",
            worst("max_gap_ms"),
            "ms, lag",
            worst("lag_max_px"),
            "px, overshoot",
            total("overshoot"),
            "arrived",
            total("at_destination"),
            "max settle",
            worst("stop_ms"),
            "ms",
        )


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        describe(evaluate(Path(arg)))
