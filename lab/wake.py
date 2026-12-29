#!/usr/bin/env python3
"""Measure contact-to-first-motion from a known local replay, including missed submissions."""

from pathlib import Path
from collections import defaultdict
import argparse
import csv
import gzip
import json
import statistics
from score import ROOT, sha, displacement
from analyze import write_table
from gesture import packets
from fixture import files


def starts(events):
    for j, (_, contact, y, flags) in enumerate(events):
        if not (flags & 8) or contact < 2_000_000:
            continue
        origin = events[j - 1][2]
        hint = events[j - 1][1] if events[j - 1][3] == 2 else contact
        first = next(z for z in events[j:] if z[2] != origin)
        yield hint, contact, first[1], origin / 65536.0


def judge(m, rows, events, *, expected_starts):
    epoch = m["epoch"]
    assert m["inputs"] == len(events)
    submissions = [r for r in rows if r["commit"]]
    result = []
    for i, (hint, contact, changed, y) in enumerate(starts(events), 1):
        # First successful *different* offset. Re-presenting the old image
        # does not improve this metric. Include the start retries that read
        # the same packet. The window ends after 300 ms or sooner on motion.
        series = [
            r for r in submissions if hint <= round((r["input"] - epoch) * 1e6) < changed + 300000
        ]
        first = next(
            (
                r
                for r in series
                if r["actual"] > 0 and abs(displacement(r["visual_offset"], y)) > 1 / 65536
            ),
            None,
        )
        prior = series[: series.index(first)] if first else series
        negatives = [r for r in prior if r["shown"] and not r["actual"]]
        result.append(
            dict(
                label=m["label"],
                trial=m["trial"],
                gesture=i,
                contact_us=contact,
                move_us=changed,
                lead_ms=0.001 * (changed - hint),
                warmup_attempts=sum(not r["measured"] for r in prior),
                first_delta=int(bool(first and round((first["input"] - epoch) * 1e6) == changed)),
                attempts=len(prior) + int(bool(first)),
                zero=len(negatives),
                changed_zero=sum(
                    abs(displacement(r["visual_offset"], y)) > 1 / 65536 for r in negatives
                ),
                unknown=sum(not r["shown"] for r in prior),
                late_return=sum(
                    r["deadline"] > 0 and r["present_end"] >= r["deadline"] for r in negatives
                ),
                early_zero=sum(0 < r["feedback"] < r["target"] for r in negatives),
                unchanged=sum(r["actual"] > 0 for r in prior),
                success=int(bool(first)),
                contact_ms=1000 * (first["actual"] - epoch) - contact * 0.001 if first else None,
                move_ms=1000 * (first["actual"] - epoch) - changed * 0.001 if first else None,
                initial_step=abs(displacement(first["visual_offset"], y)) if first else None,
                loop_wakes=m["loop_wakes"],
                pauses=m["pauses"],
                resumes=m["wakes"],
            )
        )
    # Portable replays intentionally record only "motion.csv" in the trace.
    # Count against the known fixture selected by the caller.
    if len(result) != expected_starts:
        raise ValueError(f"Expected {expected_starts} gesture starts, found {len(result)}")
    return result


def summarize(records):
    groups = defaultdict(list)
    for row in records:
        groups[row["label"]].append(row)
    table = []
    for label, g in sorted(groups.items()):
        r = dict(label=label, starts=len(g))
        for field in (
            "success",
            "first_delta",
            "warmup_attempts",
            "zero",
            "changed_zero",
            "unknown",
            "late_return",
            "early_zero",
            "unchanged",
        ):
            r[field] = sum(m[field] for m in g)
        for field in (
            "lead_ms",
            "move_ms",
            "contact_ms",
            "initial_step",
            "loop_wakes",
            "pauses",
            "resumes",
        ):
            data = [m[field] for m in g if m[field] != None]
            r[field + "_median"] = statistics.median(data) if data else None
            r[field + "_max"] = max(data) if data else None
        table.append(r)
    return table


def analyze(folder, write=True):
    out = []
    for path in sorted(folder.glob("*-*.json")):
        meta = json.loads(path.read_text())
        rel = meta["args"][meta["args"].index("--replay-motion") + 1]
        if rel not in ("lab/fixtures/" + k for k in files()):
            raise ValueError("Expected a lab fixture")
        assert (ROOT / rel).read_text() == files()[Path(rel).name]
        events = packets(ROOT / rel)
        trace = path.with_suffix(".csv.gz")
        assert sha(trace) == meta["trace_sha256"]
        with gzip.open(trace, "rt") as file:
            rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(file)]
        out.extend(
            judge(meta, rows, events, expected_starts=5 if rel == "lab/fixtures/continuous.csv" else 4)
        )
    tables = {"starts.csv": out, "wake.csv": summarize(out)}
    if write:
        for name, rows in tables.items():
            write_table(folder / name, rows)
    return tables


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    for row in analyze(args.folder, write=not args.partial)["wake.csv"]:
        print(
            row["label"],
            row["success"],
            "/",
            row["starts"],
            "moved, zeros",
            row["zero"],
            "of which changed",
            row["changed_zero"],
            "early",
            row["early_zero"],
            "motion latency median/worst ms",
            round(row["move_ms_median"], 2),
            round(row["move_ms_max"], 2),
            "first step px",
            row["initial_step_median"],
        )
