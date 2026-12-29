"""Measure scrolling during a color revision without changing the contact or stop policy."""

import argparse
import csv
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from surface import bench, report
from surface.paint import stalls
from analyze import positive, write_table
from gesture import windows, packets
from stop_pixels import recover
from score import displacement

DELAYS = (20, 50)


def design(screen, rounds=4):
    spec = bench.plan("contact", screen, False, 120, rounds)
    spec["base"] += " --driver split --metal4 --filter extend --cadence --confirm-first"
    spec["base"] += " --document worker --doc-hz 10"
    spec["cases"] = {}
    spec["seed"] += 1099
    for ms in DELAYS:
        for path, mode in [("linear", "glide-linear"), ("colors", "glide-map")]:
            spec["cases"][path + str(ms)] = f"--mode {mode} --stall {ms}"
    return spec


def span_rows(m, frames, trial_windows):
    # Reuse the ordering and representation checks only. A gesture's
    # displacement varies, so never score it against a constant clock.
    spans = stalls.score(m, frames)
    hot = [(m["epoch"] + r["begin_s"], r["expected_step"]) for r in trial_windows]
    assert len(hot) == 4
    for row in spans:
        _, start, wake, _ = m["producer_times"][row["gen"] - 1]
        vel = [v for t, v in hot if t <= start and wake <= t + 0.8]
        assert len(vel) <= 1
        row["sustained"] = int(bool(vel))
        row["moved"] = row["bad_steps"] = None
        if vel:
            group = positive(
                [
                    t
                    for t in frames
                    if t["measured"] and t["commit"] and start <= t["sampled"] and t["commit"] < wake
                ]
            )
            steps = [
                displacement(b["visual_offset"], a["visual_offset"]) for a, b in zip(group, group[1:])
            ]
            row["moved"] = sum(d * vel[0] > 0 for d in steps)
            row["bad_steps"] = sum(abs(d - vel[0]) > 1 + 1 / 65536 for d in steps)
    return spans


def active(m, frames, events):
    shown = positive([r for r in frames if r["measured"] and r["commit"]])
    for i, (start, end, _, dest) in enumerate(windows(events), 1):
        indexes = [
            j
            for j, t in enumerate(shown)
            if start <= (t["sampled"] - m["epoch"]) * 1e6 < end and int(t["event_flags"]) & 1
        ]
        result = dict(
            trial=m["trial"],
            label=m["label"],
            leg=i,
            reports=len(indexes),
            changed=0,
            after_motion=0,
            gap_ms=None,
            endpoint=0,
        )
        if indexes and indexes[0] > 0:
            seq = [shown[indexes[0] - 1]] + [shown[j] for j in indexes]
            last = seq[0]
            for idx, t in enumerate(seq[1:], 1):
                if recover(last["visual_offset"]) != recover(t["visual_offset"]):
                    dt = 1000 * (t["actual"] - last["actual"])
                    assert dt > 0
                    result["gap_ms"] = max(result["gap_ms"] or 0, dt)
                    result["changed"] += 1
                    result["after_motion"] = len(seq) - idx - 1
                    last = t
            result["endpoint"] = int(recover(seq[-1]["visual_offset"]) == recover(dest))
        yield result


def comparisons(runs):
    by_key = {(r["label"], r["iteration"]): r for r in runs}
    metrics = "cpu_ms gpu_ms gpu_mw gpu_mj gpu_us_each cpu_us_each gpu_uj_each app_mw phys_mib peak_mib clock_gaps clock_bad clean short bad_steps direct_p95_ms first_move_ms motion_gap_ms tail_peak_px settle_ms positive zero"
    results = []
    for ms in sorted({int(r["label"][6:]) for r in runs}) + [None]:
        pairs = [
            (a, by_key["colors" + k[6:], i])
            for (k, i), a in by_key.items()
            if k.startswith("linear") and (ms is None or int(k[6:]) == ms)
        ]
        assert pairs
        for field in metrics.split():
            if any(a.get(field) is None or b.get(field) is None for a, b in pairs):
                continue
            x = [a[field] for a, b in pairs]
            y = [b[field] for a, b in pairs]
            delta = [b - a for a, b in zip(x, y)]
            results.append(
                dict(
                    delay=ms if ms is not None else "all",
                    metric=field,
                    pairs=len(pairs),
                    lower=sum(d < 0 for d in delta),
                    higher=sum(d > 0 for d in delta),
                    linear_median=median(x),
                    colors_median=median(y),
                    median_delta=median(delta),
                    median_change_pct=median(100 * d / v for d, v in zip(delta, x))
                    if min(x) > 0
                    else None,
                )
            )
    return results


def supplemental(folder, results):
    events = packets(ROOT / "lab/fixtures/continuous.csv")
    spans, tails, costs = [], [], []
    grouped = defaultdict(list)
    for r in results["trials.csv"]:
        trial = r["trial"]
        m = json.loads((folder / (trial + ".json")).read_text())
        with gzip.open(folder / (trial + ".csv.gz"), "rt") as stream:
            frames = [{k: float(v) for k, v in t.items()} for t in csv.DictReader(stream)]
        win = [w for w in results["windows.csv"] if w["trial"] == trial]
        rows = span_rows(m, frames, win)
        spans += rows
        grouped[m["label"]] += rows
        moves = list(active(m, frames, events))
        assert len(moves) == 4
        tails += moves
        complete = all(t["endpoint"] and t["gap_ms"] is not None for t in moves)
        costs.append(dict(r, motion_gap_ms=max(t["gap_ms"] for t in moves) if complete else None))
    summary = []
    for k, rows in sorted(grouped.items()):
        hot = [r for r in rows if r["sustained"]]
        assert hot
        legs = [r for r in tails if r["label"] == k]
        summary.append(
            dict(
                label=k,
                stalls=len(rows),
                active_stalls=len(hot),
                median_ms=median(r["observed_ms"] for r in hot),
                at_least_two=sum(r["distinct"] >= 2 for r in hot),
                min_positive=min(r["positive"] for r in hot),
                submissions=sum(r["submissions"] for r in hot),
                positive=sum(r["positive"] for r in hot),
                bad_steps=sum(r["bad_steps"] for r in hot),
                moved=sum(r["moved"] for r in hot),
                after_motion=sum(t["after_motion"] for t in legs),
                endpoints=sum(t["endpoint"] for t in legs),
                motion_gap_ms=max((t["gap_ms"] for t in legs if t["gap_ms"] is not None), default=None),
            )
        )
    return {
        "moving.csv": tails,
        "stalls.csv": spans,
        "coasts.csv": summary,
        "change.csv": comparisons(costs),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--rounds", type=int, default=4)
    p.add_argument("--report", action="store_true")
    a = p.parse_args()
    if not a.report:
        bench.screen("contact", a.folder.resolve(), design(a.screen, a.rounds))
    tables = report.reconstruct(a.folder)
    tables.update(supplemental(a.folder, tables))
    for name, rows in tables.items():
        write_table(a.folder / name, rows)
