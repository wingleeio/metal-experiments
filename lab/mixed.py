#!/usr/bin/env python3
"""Judge the fixed synthetic gesture replay without treating idle gaps as missed refreshes."""

import argparse
import csv
import gzip
import json
from pathlib import Path
from statistics import median
from collections import defaultdict
import gesture
from score import ROOT, sha, displacement, q
from analyze import positive, write_table
from fixture import files


def score_run(meta, trace, events):
    sampled, legs = gesture.trial(meta, trace, events)
    epoch = meta["epoch"]
    submitted = [r for r in trace if r["measured"] and r["commit"]]
    direct = [
        r for r in positive(submitted) if int(r["event_flags"]) & 2 and not (int(r["event_flags"]) & 1)
    ]
    endpoint = []
    for item, (start, until, last, dest) in zip(legs, gesture.windows(events)):
        # The direction comes from the fixed input. The last movement can
        # be followed by a separate zero-delta event with phase Ended.
        last_index = next(i for i, p in enumerate(events) if p[1] == last)
        sign = 1 if displacement(dest, events[last_index - 1][2] / 65536.0) > 0 else -1
        visible = [
            r
            for r in positive(submitted)
            if int(r["event_flags"]) & 1 and start <= (r["sampled"] - epoch) * 1e6 < until
        ]
        before = [r for r in positive(submitted) if visible and r["i"] < visible[0]["i"]]
        sequence = before[-1:] + visible
        steps = [
            sign * displacement(b["visual_offset"], a["visual_offset"])
            for a, b in zip(sequence, sequence[1:])
        ]
        lag = [sign * displacement(r["source_offset"], r["visual_offset"]) for r in visible]
        item.update(
            direction=sign,
            over_one=sum(abs(d) > 1 + 1 / 65536 for d in steps),
            over_two=sum(abs(d) > 2 + 1 / 65536 for d in steps),
            reversed=sum(d < -1 / 65536 for d in steps),
            motion_steps=sum(abs(d) > 1 / 65536 for d in steps),
            held=sum(abs(d) <= 1 / 65536 for d in steps),
            ahead=sum(d < -1 / 65536 for d in lag),
            max_lag_px=max(lag, default=None),
            p95_step_px=q(list(map(abs, steps)), 95),
        )
        endpoint.append(item)
    assert len(endpoint) == 4

    def extreme(k):
        return max((r[k] for r in endpoint if r[k] != None), default=None)

    costs = dict(
        trial=meta["trial"],
        label=meta["label"],
        events=meta["inputs"],
        sampled=sampled,
        direct=len(direct),
        direct_changed=sum(r["visual_offset"] != r["source_offset"] for r in direct),
        direct_p95_ms=q([1000 * (r["actual"] - r["input"]) for r in direct], 95),
        gpu_ms=sum(max(0, r["gpu_end"] - r["gpu_start"]) for r in submitted) * 1000,
        app_cpu_ms=meta["cpu_pct"] * 10 * (meta["end"] - meta["start"]),
        peak=extreme("max_step_px"),
        gap=extreme("max_gap_ms"),
        settle=extreme("settle_ms"),
        lag=extreme("max_lag_px"),
    )
    for k in (
        "reports",
        "zero",
        "unknown",
        "over_one",
        "over_two",
        "reversed",
        "motion_steps",
        "held",
        "ahead",
        "exact",
    ):
        costs[k] = sum(r[k] for r in endpoint)
    return costs, endpoint


def summarize(runs):
    combined = defaultdict(list)
    for r in runs:
        combined[r["label"]].append(r)
    summary = []
    for label, group in sorted(combined.items()):
        v = dict(label=label, runs=len(group), gestures=4 * len(group))
        for k in (
            "events",
            "sampled",
            "direct",
            "direct_changed",
            "reports",
            "zero",
            "unknown",
            "over_one",
            "over_two",
            "reversed",
            "motion_steps",
            "held",
            "ahead",
            "exact",
        ):
            v[k] = sum(r[k] for r in group)
        for k in ("direct_p95_ms", "gpu_ms", "app_cpu_ms", "peak", "gap", "settle", "lag"):
            data = [r[k] for r in group if r[k] != None]
            v[k + "_median"] = median(data) if data else None
            v[k + "_max"] = max(data) if data else None
        summary.append(v)
    return summary


def evaluate(folder, write=True):
    fixtures = {
        m["args"][m["args"].index("--replay-motion") + 1]
        for m in (json.loads(log.read_text()) for log in folder.glob("*-*.json"))
    }
    if len(fixtures) != 1 or not fixtures <= {"lab/fixtures/mixed.csv", "lab/fixtures/continuous.csv"}:
        raise ValueError("Supply the complete mixed or continuous fixture matrix.")
    rel = next(iter(fixtures))
    path = ROOT / rel
    assert path.read_text() == files()[path.name]
    events = gesture.packets(path)
    costs = []
    legs = []
    for log in sorted(folder.glob("*-*.json")):
        m = json.loads(log.read_text())
        assert m["args"][m["args"].index("--replay-motion") + 1] == rel
        zipped = log.with_suffix(".csv.gz")
        assert sha(zipped) == m["trace_sha256"]
        with gzip.open(zipped, "rt") as f:
            trace = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        run, group = score_run(m, trace, events)
        costs.append(run)
        legs.extend(group)
    tables = {"endings.csv": legs, "gestures.csv": costs, "motion_cost.csv": summarize(costs)}
    if write:
        for k, v in tables.items():
            write_table(folder / k, v)
    return tables


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--partial", action="store_true")
    args = p.parse_args()
    for r in evaluate(args.folder, write=not args.partial)["motion_cost.csv"]:
        print(
            r["label"],
            r["exact"],
            "/",
            r["gestures"],
            "stops, shown",
            r["reports"],
            "zero",
            r["zero"],
            "direct errors",
            r["direct_changed"],
            "ahead",
            r["ahead"],
            "reversed",
            r["reversed"],
            "peak",
            round(r["peak_max"], 3),
            "px, gap",
            round(r["gap_max"], 2),
            "ms, settle",
            round(r["settle_max"], 2),
            "ms",
        )
