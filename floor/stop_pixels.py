#!/usr/bin/env python3
"""Check actual Metal readbacks against the 128 complete stop windows recorded in api0 and api1."""

import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
from work import ROOT
import analyze
import gesture
import wheel_fields
from score import displacement, sha

DATA = ROOT / "floor/data"
UNIT = 65536
PERIOD = 3072


def recover(value):
    """The trace persists nine decimal places. Only accept an unambiguous nearest Q16 unit."""
    v = float(value)
    if not 0 <= v <= PERIOD:
        raise ValueError("Invalid scroll position")
    q = v * UNIT
    if abs(q % 1 - 0.5) <= 0.501e-9 * UNIT:
        raise ValueError("Trace precision does not determine the uniform")
    return int(q + 0.5) % (PERIOD * UNIT)


def windows(gaps=None):
    events = gesture.packets(ROOT / "lab/fixtures/continuous.csv")
    raw = [dict(delivery_us=d, event_us=t, offset_q16=y, flags=f) for d, t, y, f in events]
    for display in ("api0", "api1"):
        folder = DATA / display
        with (folder / "tails.csv").open() as f:
            tails = {(r["trial"], int(r["leg"])): r for r in csv.DictReader(f)}
        for name in sorted({t for t, n in tails}):
            meta = json.loads((folder / (name + ".json")).read_text())
            args = meta["args"]
            assert "--cards" in args and "--wave" not in args
            assert (
                analyze.arg(args, "--width", None) == "1531"
                and analyze.arg(args, "--height", None) == "961"
            )
            assert analyze.arg(args, "--replay-motion", None) == "lab/fixtures/continuous.csv"
            assert analyze.arg(args, "--mode", None) in ("glide-linear", "glide-map")
            path = folder / (name + ".csv.gz")
            assert sha(path) == meta["trace_sha256"]
            with gzip.open(path, "rt") as f:
                positive = [
                    r
                    for r in csv.DictReader(f)
                    if int(r["measured"])
                    and float(r["commit"])
                    and int(r["shown"])
                    and float(r["actual"]) > 0
                ]
            assert all(int(r["generation"]) == 0 for r in positive)
            if gaps is not None:
                submitted = list(
                    wheel_fields.indexed_submissions(
                        raw, ({k: float(v) for k, v in r.items()} for r in positive), meta["epoch"]
                    )
                )
            for leg, (start, until, _, target) in enumerate(gesture.windows(events), 1):
                item = tails[name, leg]
                assert start == int(item["tail_start_us"])
                active = [
                    i
                    for i, r in enumerate(positive)
                    if int(r["event_flags"]) & 1
                    and start <= (float(r["sampled"]) - meta["epoch"]) * 1e6 < until
                ]
                assert len(active) == int(item["reports"]) and active[0] > 0
                sequence = [recover(positive[i]["visual_offset"]) for i in [active[0] - 1] + active]
                assert sequence[-1] == recover(target)
                if gaps is not None:
                    chosen = [submitted[i] for i in [active[0] - 1] + active]
                    periods = wheel_fields.coast_gaps(raw, chosen, meta["epoch"])
                    assert len(periods) == len(active)
                    assert (
                        abs(max(r["gap_ms"] for r in periods) - float(item["max_gap_ms"])) <= 0.000002
                    )
                    gaps.extend(dict(display=display, trial=name, leg=leg, **r) for r in periods)
                yield display, name, leg, int(item["direction"]), sequence


def offset_list(traces):
    return sorted({x for _, _, _, _, seq in traces for x in seq})


def estimates(source, offsets):
    with source.open() as f:
        rows = list(csv.DictReader(f))
    if [int(r["q16"]) for r in rows] != offsets:
        raise ValueError("Offset coverage differs from the original report windows")
    output = {}
    norms = {}
    for row in rows:
        n = int(row["q16"])
        y, phase = divmod(n, UNIT)
        num, den = int(row["numerator"]), int(row["denominator"])
        assert den > 0 and norms.setdefault(y, den) == den
        assert int(row["comparisons"]) == 3 and int(row["bytes"]) == 1531 * 961 * 4
        assert 0 <= int(row["changed_bytes"]) <= int(row["bytes"])
        assert re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
        assert int(row["max_error"]) >= 0
        if phase == 0:
            assert not num and not int(row["changed_bytes"]) and not int(row["max_error"])
        output[n] = (y + num / den, row["sha256"])
    return rows, output


def score(source, traces):
    rows, projected = estimates(source, offset_list(traces))
    labels = defaultdict(list)
    for display, name, leg, direction, seq in traces:
        assert direction in (-1, 1)
        for prev, curr in zip(seq, seq[1:]):
            first, ha = projected[prev]
            last, hb = projected[curr]
            step = direction * displacement(curr / UNIT, prev / UNIT)
            fitted = direction * displacement(last, first)
            labels[display].append((step, fitted, ha == hb))
    result = []
    for display, changes in labels.items():
        result.append(
            dict(
                source=source.name,
                display=display,
                windows=sum(s == display for s, *rest in traces),
                transitions=len(changes),
                q16_unchanged=sum(step == 0 for step, _, same in changes),
                repeated_on_change=sum(same and step != 0 for step, _, same in changes),
                reversed=sum(projected_step < 0 for _, projected_step, _ in changes),
                max_q16_step=max(abs(step) for step, _, _ in changes),
                max_fitted_step=max(abs(fitted) for _, fitted, _ in changes),
                over_one=sum(abs(fitted) > 1 + 1 / UNIT for _, fitted, _ in changes),
                max_step_error=max(abs(fitted - step) for step, fitted, _ in changes),
            )
        )
    return dict(
        images=len(rows),
        unique_images=len({r["sha256"] for r in rows}),
        bytes_compared=sum(int(r["bytes"]) * int(r["comparisons"]) for r in rows),
        worst_channel=max(int(r["max_error"]) for r in rows),
        max_fit_error=max(abs(displacement(f, n / UNIT)) for n, (f, _) in projected.items()),
        transitions=result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readback", type=Path, nargs="?")
    parser.add_argument(
        "--offsets", action="store_true", help="print the unique Q16 inputs for check.sh --stops"
    )
    args = parser.parse_args()
    traces = list(windows())
    if args.offsets and not args.readback:
        print(*offset_list(traces), sep="\n")
    elif args.readback and not args.offsets:
        summary = score(args.readback, traces)
        print(json.dumps(summary, indent=2))
        if summary["worst_channel"] > 2:
            raise SystemExit("More than two color codes of error")
    else:
        parser.error("choose a readback CSV or --offsets")
