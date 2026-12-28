#!/usr/bin/env python3
"""Audit sustained motion in fixed wall-clock intervals independent of attempted frames."""

import argparse, csv, gzip, json
from collections import defaultdict
from statistics import median
from pathlib import Path
from score import ROOT, displacement, sha
from analyze import write_table, positive
from gesture import packets
import wake


def sustained(meta, trace, events):
    epoch = meta["epoch"]
    hz = meta["hz"]
    assert hz == 120 and len(events) == meta["inputs"]
    submitted = [r for r in trace if r["commit"] and r["measured"]]
    shown = positive(submitted)
    strokes = list(wake.starts(events))
    assert len(strokes) == 5
    scored = []
    # The third stroke is interrupted, so it has no full one-second
    # contact window. Its reversal is scored separately.
    for leg, expected in [(1, 10), (2, 8), (4, -6), (5, -14)]:
        move = strokes[leg - 1][2]
        begin = epoch + move * 1e-6 + 0.125
        end = begin + 0.8
        window = [r for r in shown if begin <= r["actual"] < end]
        steps = [
            displacement(b["visual_offset"], a["visual_offset"]) for a, b in zip(window, window[1:])
        ]
        errors = [abs(d - expected) for d in steps]
        times = [r["actual"] for r in window]
        gaps = [b - a for a, b in zip(times, times[1:])]
        edges = [begin, *times, end]
        longest = max(b - a for a, b in zip(edges, edges[1:]))
        wrong_phase = sum(
            not (int(r["event_flags"]) & 2) or bool(int(r["event_flags"]) & 1) for r in window
        )
        irregular = sum(abs(dt * hz - 1) > 0.2 for dt in gaps)
        bad = sum(e > 1 + 1 / 65536 for e in errors)
        scored.append(
            dict(
                trial=meta["trial"],
                label=meta["label"],
                leg=leg,
                begin_s=begin - epoch,
                expected_step=expected,
                expected=96,
                positive=len(window),
                shortfall=max(0, 96 - len(window)),
                extra=max(0, len(window) - 96),
                wrong_phase=wrong_phase,
                irregular=irregular,
                steps=len(steps),
                bad_step=bad,
                repeated=sum(abs(d) <= 1 / 65536 for d in steps),
                max_error=max(errors, default=None),
                worst_ms=1000 * longest,
                clean=int(
                    len(window) == 96 and not (wrong_phase or irregular or bad) and longest * hz <= 1.2
                ),
            )
        )
    return scored


def turn(meta, trace, events):
    # Only credit the displayed response to a packet at or after the new
    # contact. It must step back against the preceding visible position.
    epoch = meta["epoch"]
    point = list(wake.starts(events))[3][2]
    shown = positive([r for r in trace if r["commit"] and r["measured"]])
    window = [
        (a, b)
        for a, b in zip(shown, shown[1:])
        if point <= round((b["input"] - epoch) * 1e6) < point + 300000
    ]
    backward = next(
        (b for a, b in window if displacement(b["visual_offset"], a["visual_offset"]) < 0), None
    )
    return dict(
        trial=meta["trial"],
        label=meta["label"],
        observed=int(bool(backward)),
        turn_ms=(backward["actual"] - epoch - point * 1e-6) * 1000 if backward else None,
        first_correct=int(bool(window and window[0][1] is backward)),
        off_source=sum(
            a["source_offset"] != a["visual_offset"] or int(a["event_flags"]) & 1 != 0
            for _, a in window
        ),
    )


def summarize(rows, turns):
    groups = defaultdict(list)
    for r in rows:
        groups[r["label"]].append(r)
    out = []
    for name, g in sorted(groups.items()):
        rev = [r for r in turns if r["label"] == name]
        delays = [r["turn_ms"] for r in rev if r["observed"]]
        row = dict(label=name, windows=len(g))
        for k in [
            "expected",
            "positive",
            "shortfall",
            "extra",
            "wrong_phase",
            "irregular",
            "steps",
            "bad_step",
            "repeated",
            "clean",
        ]:
            row[k] = sum(r[k] for r in g)
        row.update(
            worst_ms=max(r["worst_ms"] for r in g),
            max_error=max((r["max_error"] for r in g if r["max_error"] is not None), default=None),
            turns=len(rev),
            responded=len(delays),
            first_correct=sum(r["first_correct"] for r in rev),
            turn_median_ms=median(delays) if delays else None,
            turn_worst_ms=max(delays, default=None),
            off_source=sum(r["off_source"] for r in rev),
        )
        out.append(row)
    return out


def analyze(folder, write=True):
    rows, turns = [], []
    path = "lab/fixtures/continuous.csv"
    events = packets(ROOT / path)
    for item in sorted(folder.glob("*-*.json")):
        m = json.loads(item.read_text())
        assert m["args"][m["args"].index("--replay-motion") + 1] == path
        gz = item.with_suffix(".csv.gz")
        assert sha(gz) == m["trace_sha256"]
        with gzip.open(gz, "rt") as f:
            trace = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        rows.extend(sustained(m, trace, events))
        turns.append(turn(m, trace, events))
    assert rows and turns
    tables = {"strokes.csv": rows, "reversals.csv": turns, "contact.csv": summarize(rows, turns)}
    if write:
        for name, records in tables.items():
            write_table(folder / name, records)
    return tables


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    for row in analyze(p.parse_args().folder)["contact.csv"]:
        print(row)
