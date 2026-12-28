#!/usr/bin/env python3
"""Evaluate every measured opportunity. Uses only the Python standard library."""

from collections import defaultdict
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def q(values, percentile):
    return analyze.quantile(values, percentile / 100)


def displacement(b, a):
    return (b - a + 1536) % 3072 - 1536


def path(t, speed, wave):
    if not wave:
        return t * speed
    u = t % 2
    v = min(0.8, u) if u < 1 else max(0.0, 1.8 - u)
    return speed * (0.8 / math.pi) * (1 - math.cos(math.pi * v / 0.8))


def power(samples, start, end):
    measured = [s for s in samples if start <= s["start"] < s["end"] <= end]
    if not measured:
        return {}
    seconds = sum(v["end"] - v["start"] for v in measured)
    if any(abs(a["end"] - b["start"]) > 1e-6 for a, b in zip(measured, measured[1:])):
        raise ValueError("discontinuous meter samples")
    if seconds / (end - start) < 0.8:
        raise ValueError("energy coverage below 80%")
    out = dict(energy_seconds=seconds, energy_coverage=seconds / (end - start))
    for key in ("gpu", "alt_gpu", "cpu", "dram"):
        readings = [v[key + "_mj"] for v in measured]
        if all(math.isfinite(v) and v >= 0 for v in readings) and max(readings) > 0:
            out[key + "_mw"] = sum(readings) / seconds
    return out


def judge(meta, rows, pwr):
    # Original independent analyzer validates GPU completion, submission order,
    # visibility, slots, trace fields and resource generation numbers.
    base, samples = analyze.analyze(meta, rows)
    args = meta["args"]
    hz = meta["hz"]
    speed = float(analyze.arg(args, "--speed", 6000))
    wave = "--wave" in args
    logical = base["mode"]
    timed = logical in ("clock", "tape")
    measured = [r for r in rows if r["measured"]]
    submitted = [r for r in measured if r["commit"] > 0]
    shown = analyze.positive(submitted)
    rate = meta["end"] - meta["start"]
    target = analyze.intervals([r["target"] for r in measured], hz)
    seen = analyze.intervals([r["actual"] for r in shown], hz)
    complete = len(shown) == len(measured)
    opportunities = len(measured) + target["missing"]
    window_ok = abs(len(measured) - hz * rate) <= 2
    # At 60 Hz on a 120 Hz panel, 8.33/25 ms alternation is a pacing failure
    # even when the mean rate and total number of reports look perfect.
    regular = all(
        not g[k] for g in [target, seen] for k in ["missing", "duplicate", "irregular", "reversed"]
    )
    cadence = bool(shown and window_ok and complete and regular)
    direct = bool(
        submitted and all(r["deadline"] > 0 and r["called"] and r["present_end"] > 0 for r in submitted)
    )
    late = sum(r["deadline"] > 0 and r["present_end"] >= r["deadline"] for r in submitted)
    phase = sum(r["target"] > 0 and abs(r["actual"] - r["target"]) * hz > 0.5 for r in shown)
    motion = []
    err = []
    held = jump = overshoot = 0
    for r in shown:
        when = (r["content"] if logical == "tape" else r["target"]) - meta["epoch"]
        motion.append(path(when, speed, wave))
        if wave and not -0.5 <= r["offset"] <= speed * 1.6 / math.pi + 0.5:
            overshoot += 1
    for i, (a, b) in enumerate(zip(shown, shown[1:])):
        step = displacement(b["offset"], a["offset"])
        truth = motion[i + 1] - motion[i] if wave else speed / hz
        err.append(abs(step - truth))
        # Also detect a freeze hidden by old timestamps in reversing motion.
        unconstrained = path(
            (b["target"] if logical == "clock" else b["content"]) - meta["epoch"], speed, wave
        )
        should_move = unconstrained - path(
            (b["target"] if logical == "clock" else b["content"]) - meta["epoch"] - 1 / hz, speed, wave
        )
        held += int(step == 0 and abs(should_move) > 1)
        jump += int(abs(step) > abs(speed / hz) + 1.00001)
    bad = sum(x > 1.00001 for x in err)
    quality = bool(err and not (bad or overshoot or jump or held))
    durations = [
        (r["actual"] - r["input"]) * 1000 for r in shown if r["input"] > meta["epoch"] + 0.000002
    ]
    ages = [
        (r["actual"] - r["content"]) * 1000 for r in shown if r["content"] > meta["epoch"] + 0.000002
    ]
    gpu_valid = [r for r in submitted if r["gpu_end"] >= r["gpu_start"] > 0]
    assert len(gpu_valid) == len(submitted) or not timed, "incomplete command GPU times"
    if "--counters" in args and len(submitted) != base["paired_stage_samples"]:
        raise ValueError("invalid stage boundaries")
    result = dict(
        label=meta["label"],
        iteration=meta["iteration"],
        trial=meta["trial"],
        duration=rate,
        hz=hz,
        width=meta["width"],
        height=meta["height"],
        speed=speed,
        mode=logical,
        stage=int("--counters" in args),
        wave=int(wave),
        busy_pct=meta["machine_busy_pct"],
        cpu_pct=meta["cpu_pct"],
        cpu_us_per_submit=base["app_cpu_us_per_submission"],
        cpu_us_per_shown=base["app_cpu_us_per_positive"],
        ws_pct=base["ws_pct"],
        footprint_mib=meta["phys_end"] / 2**20,
        metal_mib=meta["metal_end"] / 2**20,
        content_kib=meta["content_resources"] / 1024,
        submitted=len(submitted),
        positive=len(shown),
        zero=meta["zero"],
        unknown=meta["unknown"],
        callbacks=len(measured),
        late_returns=late,
        phase_errors=phase,
        deadline_observed=int(direct),
        gpu_after_target=base["gpu_after_target"],
        late_callbacks=base["late_callbacks"],
        queue_p99_us=q(samples["to_gpu_us"], 99),
        gpu_p50_us=q(samples["gpu_us"], 50),
        gpu_p99_us=q(samples["gpu_us"], 99),
        cpu_p50_us=q(samples["critical_us"], 50),
        cpu_p99_us=q(samples["critical_us"], 99),
        record_p99_us=q(samples["record_us"], 99),
        fragment_p99_us=base.get("fragment_us_99"),
        vertex_p99_us=base.get("vertex_us_99"),
        input_p95_ms=q(durations, 95),
        motion_p50_ms=q(ages, 50),
        motion_p95_ms=q(ages, 95),
        motion_p99_ms=q(ages, 99),
        worst_input_ms=max(durations, default=None),
        shown_per_s=len(shown) / rate,
        skips=base["skipped_count"],
    )
    result.update(power(pwr, meta["start"], meta["end"]))
    if timed:
        result.update(
            opportunities=opportunities,
            misses=opportunities - len(shown),
            miss_pct=100 * (opportunities - len(shown)) / opportunities,
            target_missing=target["missing"],
            reported_missing=seen["missing"],
            gap_max_ms=seen["max_ms"],
            bad_intervals=seen["irregular"] + seen["duplicate"] + seen["reversed"],
            all_steps=len(err),
            bad_steps=bad,
            held=held,
            jumps=jump,
            overshoot=overshoot,
            step_error_p99=q(err, 99),
            step_error_max=max(err, default=None),
            cadence_pass=int(cadence),
            motion_pass=int(quality),
            strict_pass=int(
                cadence
                and quality
                and direct
                and late == 0
                and phase == 0
                and not base["gpu_after_target"]
            ),
        )
    return result


def summarize(items):
    groups = defaultdict(list)
    for row in items:
        groups[row["label"]].append(row)
    sums = []
    for label, group in sorted(groups.items()):
        row = {"label": label, "trials": len(group)}
        for key in (
            "submitted",
            "positive",
            "zero",
            "unknown",
            "callbacks",
            "opportunities",
            "misses",
            "target_missing",
            "reported_missing",
            "bad_intervals",
            "skips",
            "late_returns",
            "phase_errors",
            "late_callbacks",
            "gpu_after_target",
            "all_steps",
            "bad_steps",
            "jumps",
            "overshoot",
            "held",
            "cadence_pass",
            "motion_pass",
            "strict_pass",
            "deadline_observed",
        ):
            if all(key in x for x in group):
                row[key] = sum(x[key] for x in group)
        for key in (
            "cpu_pct",
            "busy_pct",
            "cpu_us_per_submit",
            "cpu_us_per_shown",
            "footprint_mib",
            "metal_mib",
            "content_kib",
            "shown_per_s",
            "gpu_p50_us",
            "gpu_p99_us",
            "cpu_p50_us",
            "cpu_p99_us",
            "record_p99_us",
            "ws_pct",
            "queue_p99_us",
            "input_p95_ms",
            "motion_p50_ms",
            "motion_p95_ms",
            "motion_p99_ms",
            "gpu_mw",
            "alt_gpu_mw",
            "cpu_mw",
            "dram_mw",
            "vertex_p99_us",
            "fragment_p99_us",
            "step_error_p99",
            "miss_pct",
        ):
            if all(x.get(key) is not None for x in group):
                row[key] = median(x[key] for x in group)
        for key in ("gap_max_ms", "step_error_max", "worst_input_ms", "miss_pct"):
            if all(x.get(key) is not None for x in group):
                row["worst_" + key] = max(x[key] for x in group)
        if row.get("opportunities"):
            row["pooled_miss_pct"] = 100 * row["misses"] / row["opportunities"]
        sums.append(row)
    return sums


def score(folder, partial=False, write=True):
    env = json.loads((folder / "environment.json").read_text())
    pwr = []
    if "energy_sha256" in env:
        file = folder / "energy.csv"
        assert sha(file) == env["energy_sha256"]
        with file.open() as f:
            pwr = [{k: float(v) for k, v in s.items()} for s in csv.DictReader(f)]
    data = []
    for i, group in enumerate(env["schedule"], 1):
        for label in group:
            file = folder / f"{label}-{i:02}.json"
            if partial and not file.exists():
                continue
            meta = json.loads(file.read_text())
            assert meta["trial"] == file.stem and meta["iteration"] == i and meta["label"] == label
            zipped = file.with_suffix(".csv.gz")
            assert sha(zipped) == meta["trace_sha256"]
            with gzip.open(zipped, "rt") as f:
                trace = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
            data.append(judge(meta, trace, pwr))
    summary = summarize(data)
    if write and not partial:
        analyze.write_table(folder / "trials.csv", data)
        analyze.write_table(folder / "score.csv", summary)
    return data, summary


def render(summary):
    print("label            n   clean    miss%   age95   cpu99   gpu99    mW   KiB   worstStep")
    for r in summary:

        def fmt(key):
            return f"{r[key]:7.2f}" if key in r else "      -"

        print(
            f"{r['label']:16} {r['trials']} {r.get('strict_pass', '-'):>5} "
            + " ".join(
                fmt(k)
                for k in [
                    "pooled_miss_pct",
                    "motion_p95_ms",
                    "cpu_p99_us",
                    "gpu_p99_us",
                    "gpu_mw",
                    "content_kib",
                    "worst_step_error_max",
                ]
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="+", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    for d in args.folder:
        render(score(d, args.partial)[1])
