#!/usr/bin/env python3
"""Audit whole-drawable and synchronized-edge results without fabricating GPU timings."""

import argparse
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import random
import shlex
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lab"), str(ROOT / "scripts"), str(ROOT / "floor")]
import analyze
from score import displacement, power, q, sha
import continuous
import finish
import gesture
import mixed
import wake
from work import meter, states


def readings(m, trace, samples):
    base, times = analyze.analyze(m, trace)
    assert not m["exit_status"] and not m["occlusions"]
    assert m["callbacks_total"] == len(trace)
    # A callback arriving after its deadline is a miss, not grounds for
    # removing it. CADisplayLink and asynchronous acquisition have no deadline.
    deadlines = base["driver"] in ("split", "surface")
    assert all(t["i"] == i and t["callback"] > 0 for i, t in enumerate(trace))
    if deadlines:
        assert all(0 < t["deadline"] <= t["target"] for t in trace)
    else:
        assert all(t["deadline"] == 0 for t in trace)
    assert all(a["callback"] <= b["callback"] for a, b in zip(trace, trace[1:]))
    assert all(t["measured"] == int(m["start"] <= t["callback"] < m["end"]) for t in trace)
    calls = [t for t in trace if t["commit"] and t["measured"]]
    shown = analyze.positive(calls)
    assert all(t["actual"] >= t["present"] for t in shown)
    elapsed = m["end"] - m["start"]
    surface = base["driver"] == "surface"
    n = len(shown)
    cpu = m["cpu_pct"] * 1e4 * elapsed
    gpu = times["gpu_us"]
    assert len(gpu) == (0 if surface else len(calls))
    cost = power(samples, m["start"], m["end"])
    assert "gpu_mw" in cost
    cost.update(states(samples, m["start"], m["end"]))
    work = [(max(t["present_end"], t["returned"]) - t["sampled"]) * 1.0e6 for t in calls]
    active = 100 - cost["gpu_off_pct"] if "gpu_off_pct" in cost else None
    app_uj = m["process_energy_nj"] * 0.001
    item = dict(
        trial=m["trial"],
        label=m["label"],
        iteration=m["iteration"],
        feedback="edge" if surface else "viewport",
        seconds=elapsed,
        cpu_pct=m["cpu_pct"],
        cpu_ms=cpu / 1000,
        gpu_ms=sum(gpu) / 1000 if not surface else None,
        app_mj=app_uj / 1000,
        gpu_mj=cost["gpu_mw"] * elapsed,
        ws_pct=m["windowserver_whole_run_pct"],
        busy_pct=m["machine_busy_pct"],
        thermal=m["thermal_state"],
        cpu_us_each=cpu / n if n else None,
        app_mw=app_uj / 1000 / elapsed,
        app_uj_each=app_uj / n if n else None,
        gpu_commands=0 if surface else len(calls),
        gpu_us_each=sum(gpu) / n if n and not surface else None,
        gpu_us_submit=sum(gpu) / len(gpu) if gpu else None,
        gpu_us_p99=q(gpu, 99),
        gpu_on_pct=active,
        gpu_uj_each=cost["gpu_mw"] * 1000 * elapsed / n if n else None,
        gpu_on_us_each=1.0e4 * active * elapsed / n if n and active is not None else None,
        sample_to_submit_us_p99=q(work, 99),
        callback_to_submit_us_p99=base["critical_us_99"],
        cache_gpu_us=m.get("cache_gpu_us"),
        cache_mib=m.get("ca_image_bytes", 0) / 2**20,
        phys_mib=m["phys_end"] / 2**20,
        peak_mib=m["peak_bytes"] / 2**20,
        start_mib=m["phys_start"] / 2**20,
        resident_mib=m["resident_end"] / 2**20,
        graphics_mib=m["graphics_end"] / 2**20,
        pauses=m["pauses"],
        wakes=m["wakes"],
        loop_wakes=m["loop_wakes"],
        retries=m["retries"],
        last_failed=m["last_failed"],
        caught_up=m["caught_up"],
        deferred=m.get("deferred_samples", 0),
        latched=m.get("late_samples", 0),
        callbacks=m["callbacks"],
        submitted=m["submitted"],
        positive=n,
        zero=m["zero"],
        unknown=m["unknown"],
        clean_callbacks=base["clean_skips"],
        skipped=base["skipped_count"],
        first_ms=base["first_shown_ms"],
        late_callback=sum(t["callback"] >= t["deadline"] for t in trace if t["measured"])
        if deadlines
        else None,
        late_return=sum(t["present_end"] >= t["deadline"] for t in calls) if deadlines else None,
        late_transaction=sum(t["returned"] >= t["deadline"] for t in calls) if surface else None,
        zero_pct=base["zero_pct"],
        callback_age_ms=q([(t["actual"] - t["callback"]) * 1000 for t in shown], 50),
        **cost,
    )
    return item, calls, shown


def clock(row, m, trace, shown):
    hz = m["hz"]
    speed = float(analyze.arg(m["args"], "--speed", None))
    timed = [r for r in trace if r["measured"]]
    step = speed / hz
    intervals = analyze.intervals([t["actual"] for t in shown], hz)
    slots = analyze.intervals([t["target"] for t in timed], hz)
    moves = [displacement(b["visual_offset"], a["visual_offset"]) for a, b in zip(shown, shown[1:])]
    errs = [abs(move - step) for move in moves]
    assert shown and timed
    row.update(
        refreshes=(m["end"] - m["start"]) * hz,
        present_hz=len(shown) / (m["end"] - m["start"]),
        clock_gaps=intervals["missing"],
        clock_duplicates=intervals["duplicate"],
        clock_backwards=intervals["reversed"],
        clock_worst_ms=intervals["max_ms"],
        clock_start_ms=(timed[0]["callback"] - m["start"]) * 1000,
        clock_end_ms=(m["end"] - timed[-1]["callback"]) * 1000,
        target_gaps=slots["missing"],
        target_duplicates=slots["duplicate"],
        clock_steps=len(errs),
        clock_bad=sum(d > 1 + 1 / 65536 for d in errs),
        clock_repeated=sum(abs(d) <= 1 / 65536 for d in moves),
        clock_max_error=max(errs, default=None),
    )


def motion(row, m, trace, calls, events, contact):
    cost, tails = mixed.score_run(m, trace, events)
    starts = wake.judge(m, trace, events, expected_starts=5 if contact else 4)
    profiles = finish.tail(m, trace, events)
    for endpoint, profile in zip(tails, profiles):
        assert endpoint["leg"] == profile["leg"] and endpoint["reports"] == profile["positive"]
        endpoint.update(profile)
    variation = [p["variation_per_px"] for p in profiles if p["variation_per_px"] is not None]
    half = [p["half_ms"] for p in profiles if p["half_ms"] is not None]
    direct = [t for t in calls if int(t["event_flags"]) & 2 and not int(t["event_flags"]) & 1]
    begins = [t["move_ms"] for t in starts if t["success"]]
    row.update(
        events=len(events),
        sampled=cost["sampled"],
        starts=len(begins),
        touches=len(starts),
        first_move_ms=median(begins) if begins else None,
        slowest_move_ms=max(begins, default=None),
        first_delta=sum(t["first_delta"] for t in starts),
        wake_zero=sum(t["zero"] for t in starts),
        direct_changed=sum(t["visual_offset"] != t["source_offset"] for t in direct),
        direct_p95_ms=cost["direct_p95_ms"],
        stops=cost["exact"],
        legs=len(tails),
        settle_ms=max((t["settle_ms"] for t in tails if t["exact"]), default=None),
        tail_steps=cost["motion_steps"],
        tail_peak_px=cost["peak"],
        tail_over=cost["over_one"],
        tail_back=cost["reversed"],
        tail_ahead=cost["ahead"],
        tail_lag_px=cost["lag"],
        tail_hold=cost["held"],
        tail_gap_ms=cost["gap"],
        tail_variation=median(variation) if variation else None,
        half_ms=max(half, default=None),
        tail_zero=cost["zero"],
    )
    wins = []
    if contact:
        wins = continuous.sustained(m, trace, events)
        turn = continuous.turn(m, trace, events)
        row.update(
            windows=len(wins),
            clean=sum(w["clean"] for w in wins),
            contact_expected=sum(w["expected"] for w in wins),
            contact_shown=sum(w["positive"] for w in wins),
            short=sum(w["shortfall"] for w in wins),
            extra=sum(w["extra"] for w in wins),
            bad_steps=sum(w["bad_step"] for w in wins),
            repeated=sum(w["repeated"] for w in wins),
            irregular=sum(w["irregular"] for w in wins),
            wrong_phase=sum(w["wrong_phase"] for w in wins),
            turns=turn["observed"],
            first_correct=turn["first_correct"],
            turn_ms=turn["turn_ms"],
        )
    return tails, starts, wins


def one(m, trace, samples):
    row, calls, shown = readings(m, trace, samples)
    if m["suite"] == "clock":
        clock(row, m, trace, shown)
    elif m["suite"] in ("contact", "mixed"):
        path = ROOT / analyze.arg(m["args"], "--replay-motion", "")
        assert path == ROOT / "lab" / "fixtures" / (
            "continuous.csv" if m["suite"] == "contact" else "mixed.csv"
        )
        return row, *motion(row, m, trace, calls, gesture.packets(path), m["suite"] == "contact")
    else:
        assert m["suite"] == "idle"
    return row, [], [], []


TOTALS = set(
    """
callbacks submitted positive zero unknown late_callback late_return late_transaction clean_callbacks skipped last_failed caught_up
pauses wakes retries deferred latched starts touches first_delta wake_zero direct_changed stops legs
tail_steps tail_over tail_hold tail_back tail_ahead tail_zero windows clean contact_expected contact_shown short extra
bad_steps repeated irregular wrong_phase turns first_correct clock_gaps clock_duplicates clock_backwards
target_gaps target_duplicates clock_steps clock_bad clock_repeated gpu_commands
""".split()
)


def aggregate(rows):
    grouped = defaultdict(list)
    for t in rows:
        grouped[t["label"]].append(t)
    out = []
    for label, group in sorted(grouped.items()):
        stats = dict(label=label, runs=len(group), feedback=group[0]["feedback"])
        for k in group[0]:
            if k in ("trial", "label", "iteration", "feedback"):
                continue
            xs = [t.get(k) for t in group]
            stats[k] = None if None in xs else sum(xs) if k in TOTALS else median(xs)
        for k in (
            "peak_mib",
            "slowest_move_ms",
            "settle_ms",
            "tail_peak_px",
            "tail_lag_px",
            "tail_gap_ms",
            "half_ms",
            "clock_worst_ms",
        ):
            if k in stats:
                stats["worst_" + k] = max((t[k] for t in group if t[k] is not None), default=None)
        if stats["submitted"]:
            stats["zero_pct"] = 100 * stats["zero"] / stats["submitted"]
        if "clock_gaps" in stats:
            stats["gap_pct"] = (
                100 * stats["clock_gaps"] / (stats["positive"] - len(group) + stats["clock_gaps"])
            )
        out.append(stats)
    return out


def paired(rows):
    blocks = defaultdict(dict)
    for t in rows:
        blocks[t["iteration"]][t["label"]] = t
    out = []
    labels = sorted({t["label"] for t in rows} - {"glide", "original"})
    for ref in ("glide", "original", "map", "extended"):
        for label in labels:
            if label == ref:
                continue
            pairs = [(b[ref], b[label]) for b in blocks.values() if label in b and ref in b]
            if not pairs:
                continue
            for k in """cpu_pct cpu_ms gpu_ms app_mj gpu_mj cpu_us_each app_mw app_uj_each gpu_us_each gpu_us_submit gpu_us_p99 gpu_mw
                alt_gpu_mw gpu_uj_each gpu_on_pct gpu_on_us_each cpu_mw dram_mw ws_pct phys_mib peak_mib
                sample_to_submit_us_p99 first_move_ms direct_p95_ms settle_ms tail_variation half_ms clean short bad_steps clock_gaps
                clock_bad zero""".split():
                if any(a.get(k) is None or b.get(k) is None for a, b in pairs):
                    continue
                differences = [b[k] - a[k] for a, b in pairs]
                rel = [100 * (b[k] - a[k]) / a[k] for a, b in pairs if a[k]]
                out.append(
                    dict(
                        reference=ref,
                        label=label,
                        metric=k,
                        runs=len(pairs),
                        lower=sum(d < 0 for d in differences),
                        higher=sum(d > 0 for d in differences),
                        reference_median=median(a[k] for a, b in pairs),
                        candidate_median=median(b[k] for a, b in pairs),
                        median_delta=median(differences),
                        median_change_pct=median(rel) if len(rel) == len(pairs) else None,
                        min_delta=min(differences),
                        max_delta=max(differences),
                    )
                )
    return out


def reconstruct(folder, *, interrupted_before=None):
    """Require the complete plan by default. One documented abort has an exact, audited prefix."""
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    env = json.loads((folder / "environment.json").read_text())
    plan = env["plan"]
    assert not env["meter_status"] and env["energy_sha256"] == sha(folder / "energy.csv")
    assert env["seed"] == plan["seed"]
    rng = random.Random(plan["seed"])
    order = plan["order"][:]
    assert len(order) == len(set(order)) == len(plan["cases"])
    assert set(order) == set(plan["cases"])
    assert len(env["schedule"]) == plan["rounds"]
    samples = meter(folder)
    assert all(math.isfinite(t[k]) for t in samples for k in ("start", "end"))
    assert all(t["end"] > t["start"] for t in samples)
    assert all(a["end"] == b["start"] for a, b in zip(samples, samples[1:]))
    rows, ends, starts, windows = [], [], [], []
    last = 0.0
    cutoff = None
    for i, block in enumerate(env["schedule"], 1):
        if i % 2 == 1:
            rng.shuffle(order)
        else:
            order.reverse()
        assert order == block
        for label in block:
            trial = f"{label}-{i:02}"
            if trial == interrupted_before:
                cutoff = i
            if cutoff is not None:
                continue
            m = json.loads((folder / (trial + ".json")).read_text())
            flags = shlex.split(plan["base"] + " " + plan["cases"][label])
            opts = [
                "--seconds",
                str(float(plan["seconds"])),
                "--warmup",
                str(float(plan["warmup"])),
                *flags,
            ]
            assert m["trial"] == trial and m["suite"] == env["suite"] and m["args"] == opts
            assert m["label"] == label and m["iteration"] == i
            for k in ("screen", "width", "height", "hz"):
                assert m[k] == int(analyze.arg(flags, "--" + k, -1))
            assert m["max_hz"] >= m["hz"] and last < m["epoch"] <= m["start"] < m["end"]
            last = m["end"]
            data = folder / (trial + ".csv.gz")
            assert sha(data) == m["trace_sha256"]
            with gzip.open(data, "rt") as f:
                trace = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
            assert all(math.isfinite(x) for r in trace for x in r.values())
            result, tails, onsets, wins = one(m, trace, samples)
            rows.append(result)
            ends += tails
            starts += onsets
            windows += wins
    expected = {k["trial"] for k in rows}
    assert expected == {f.stem for f in folder.glob("*-*.json")}
    assert expected == {f.name[:-7] for f in folder.glob("*.csv.gz")}
    # Keep the complete timing records for all finished processes, even
    # an unpaired one. Only whole blocks are eligible for comparison.
    if interrupted_before is not None:
        assert cutoff is not None and cutoff > 1
    matched = [r for r in rows if cutoff is None or r["iteration"] < cutoff]
    assert len(matched) == (plan["rounds"] if cutoff is None else cutoff - 1) * len(order)
    return {
        file: rows
        for file, rows in {
            "trials.csv": rows,
            "tails.csv": ends,
            "starts.csv": starts,
            "windows.csv": windows,
            "summary.csv": aggregate(matched),
            "paired.csv": paired(matched),
        }.items()
        if rows
    }


def generate(folder, dest=None):
    for name, items in reconstruct(folder).items():
        analyze.write_table((dest or folder) / name, items)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="+", type=Path)
    for folder in p.parse_args().folders:
        generate(folder)
