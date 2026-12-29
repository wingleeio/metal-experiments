#!/usr/bin/env python3
"""Reconstruct display costs and independent motion checks from per-attempt logs."""

import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
import random
import shlex
from statistics import median
import sys

from work import ROOT, meter, states
import trajectory

sys.path.insert(0, str(ROOT / "lab"))
from score import displacement, power, q, sha
import analyze
import continuous
import intervals
import episodes
import feedback
import gesture
import mixed
import wake


def rate(a, b):
    return a / b if b else None


def link_health(meta, trace, trial):
    """Score end effects and actual presentation without silently dropping callbacks."""
    hz = meta["hz"]
    period = 1 / hz
    measured = [t for t in trace if t["measured"]]
    shown = [t for t in measured if t["commit"] and t["shown"] and t["actual"] > 0]
    assert len(shown) == trial["positive"]
    assert measured and all(t["target"] > t["deadline"] > 0 for t in measured)
    lead = 1000 * (measured[0]["callback"] - meta["start"])
    end = 1000 * (meta["end"] - measured[-1]["callback"])
    short = max(0, int((meta["end"] - meta["start"]) * hz) - len(measured))
    edge = max(lead, end) > 1200 * period
    predict = [1000 * (t["target"] - t["callback"]) for t in measured]
    observed = [1000 * (t["actual"] - t["callback"]) for t in shown]
    diff = [(t["actual"] - t["target"]) * hz for t in shown]
    irregular = sum(abs((b["actual"] - a["actual"]) * hz - 1) > 0.2 for a, b in zip(shown, shown[1:]))
    wrong_grid = sum(
        abs((b["target"] - a["target"]) * hz - 1) > 0.2 for a, b in zip(measured, measured[1:])
    )
    # A one-period phase shift can still be regular. Report that separately.
    ok = (
        not edge
        and not short
        and len(measured) == len(shown)
        and len(shown) > 1
        and not wrong_grid
        and not irregular
        and not trial["step_errors"]
    )
    return dict(
        trial=meta["trial"],
        label=meta["label"],
        covered=int(ok),
        callbacks=len(measured),
        positive=len(shown),
        start_ms=lead,
        end_ms=end,
        edge_warning=int(edge),
        short_count=short,
        irregular_targets=wrong_grid,
        irregular_intervals=irregular,
        bad_steps=trial["step_errors"],
        predicted_ms=median(predict),
        actual_ms=median(observed) if observed else None,
        actual_p95_ms=q(observed, 95) if observed else None,
        early=sum(t < -0.2 for t in diff),
        late=sum(t > 0.2 for t in diff),
        within=sum(abs(t) <= 0.2 for t in diff),
        matched=int(ok and all(abs(t) <= 0.2 for t in diff)),
    )


def grid_requests(meta, trace):
    # This is an audit of the chosen request. A requested time is not a
    # display target reported by a link. Verify it even for unseen frames.
    period = 1 / meta["hz"]
    latest = set()
    total = assigned = zero = 0
    leads, slips = [], []
    for r in trace:
        a, t, req = r["anchor"], r["callback"], r["request"]
        if a != 0 and a not in latest:
            raise ValueError("Feedback must come from an earlier positive frame")
        if r["actual"] > 0:
            latest.add(r["actual"])
        if req:
            if not (0 < a <= t + 1e-9 and t - a <= 4 * period + 1e-9):
                raise ValueError("Invalid grid anchor")
            lead = req - t + 0.00025
            n = round((req - a + 0.00025) / period)
            # Bound comparisons by the CSV nanosecond serialization error.
            if (
                not (period - 2e-9 <= lead <= 2 * period + 2e-9)
                or abs(a + n * period - 0.00025 - req) > 2e-9
            ):
                raise ValueError("Incorrect phase or lead")
        elif a and -1e-9 < t - a < 4 * period - 1e-9:
            raise ValueError("Unexpected immediate fallback")
        if not r["commit"] or not r["measured"]:
            continue
        total += 1
        if req:
            assigned += 1
            leads.append(1000 * (req - t))
            if r["actual"]:
                slips.append((r["actual"] - req - 0.00025) / period)
            else:
                zero += int(r["shown"])
    return dict(
        trial=meta["trial"],
        submits=total,
        requested=assigned,
        fallback=total - assigned,
        requested_zero=zero,
        requested_positive=len(slips),
        lead_ms=median(leads) if leads else None,
        outside_late=sum(t > 0.2 for t in slips),
        outside_early=sum(t < -0.2 for t in slips),
        within=sum(abs(t) <= 0.2 for t in slips),
    )


def one(m, trace, readings):
    base, samples = analyze.analyze(m, trace)
    args = m["args"]
    driver = base["driver"]
    elapsed = m["end"] - m["start"]
    calls = [r for r in trace if r["commit"] and r["measured"]]
    shown = analyze.positive(calls)
    assert all(r["gpu_end"] >= r["gpu_start"] > 0 for r in calls)
    assert all(a["i"] + 1 == b["i"] for a, b in zip(trace, trace[1:]))
    assert all(bool(t["measured"]) == (m["start"] <= t["callback"] < m["end"]) for t in trace)
    mode = analyze.arg(args, "--mode", "retained")
    cpu_ms = m["cpu_pct"] * 10 * elapsed
    n, p = len(calls), len(shown)
    gpu_ms = sum(samples["gpu_us"]) * 0.001
    gpu_full = power(readings, m["start"], m["end"])
    assert gpu_full.get("gpu_mw", 0) > 0
    changes = sum(
        abs(displacement(b["visual_offset"], a["visual_offset"])) > 1 / 65536
        for a, b in zip(shown, shown[1:])
    )
    row = dict(
        trial=m["trial"],
        label=m["label"],
        round=m["iteration"],
        screen=m["screen"],
        hz=m["hz"],
        driver=driver,
        mode=mode,
        evidence="model" if driver == "layer" else "clear" if mode == "glide-empty" else "drawable",
        seconds=elapsed,
        busy_pct=m["machine_busy_pct"],
        thermal=m["thermal_state"],
        app_cpu_pct=m["cpu_pct"],
        cpu_ms=cpu_ms,
        cpu_us_per_submit=rate(cpu_ms * 1000, n),
        cpu_us_per_positive=rate(cpu_ms * 1000, p),
        gpu_ms=gpu_ms,
        gpu_us_per_submit=rate(gpu_ms * 1000, n),
        gpu_us_per_positive=rate(gpu_ms * 1000, p),
        gpu_us_p50=q(samples["gpu_us"], 50),
        gpu_us_p99=q(samples["gpu_us"], 99),
        cpu_path_us_p50=q(samples["critical_us"], 50),
        cpu_path_us_p99=q(samples["critical_us"], 99),
        draw_us_p99=q(samples["draw_us"], 99),
        acquire_us_p99=q(samples["fetch_us"], 99),
        queue_us_p99=q(samples["to_gpu_us"], 99),
        ws_launch_pct=m["windowserver_whole_run_pct"],
        process_mw=rate(m.get("process_energy_nj", 0) / 1e6, elapsed)
        if m.get("process_energy_nj")
        else None,
        instructions=m.get("instructions"),
        instructions_per_submit=rate(m.get("instructions", 0), n),
        cycles=m.get("cycles"),
        interrupt_wakes=m.get("interrupt_wakes"),
        loop_wakes=None if "--submit-on-worker" in args or driver == "layer" else m["loop_wakes"],
        start_mib=m["phys_start"] / 2**20,
        end_mib=m["phys_end"] / 2**20,
        peak_mib=m.get("peak_bytes", 0) / 2**20,
        content_kib=m["content_resources"] / 1024,
        ca_mib=m["ca_image_bytes"] / 2**20,
        device_mib=m["metal_end"] / 2**20,
        retires=m.get("retirements", 0),
        retire_failed=m.get("retire_failed", 0),
        published=m["published"],
        promoted=m["promotions"],
        producer_skips=m["producer_skips"],
        callbacks=m["callbacks"],
        first_paint=int(bool(analyze.positive(trace))) if driver != "layer" else None,
        first_paint_ms=base["first_shown_ms"],
        warm_positive=sum(r["actual"] > 0 and not r["measured"] for r in trace),
        warm_zero=sum(r["shown"] and r["actual"] == 0 and not r["measured"] for r in trace),
        inputs=m["inputs"],
        submits=n,
        positive=p,
        zero=m["zero"],
        unknown=m["unknown"],
        changes=changes if mode != "glide-empty" and driver != "layer" else None,
        missed_calls=base["skipped_count"],
        clean_skips=base["clean_skips"],
        retries=m["retries"],
        retry_limit=m["last_failed"],
        late_calls=sum(
            r["called"] and r["deadline"] > 0 and r["present_end"] >= r["deadline"] for r in calls
        )
        if driver == "split"
        else None,
        late_gpu=sum(r["gpu_end"] >= r["target"] for r in calls) if driver == "split" else None,
        model_changes=base["layer_updates"],
        **gpu_full,
        **states(readings, m["start"], m["end"]),
    )
    if "recolors" in m:
        row.update(
            recolors=m["recolors"],
            paint_template_kib=m["paint_template_bytes"] / 1024,
        )
    if "graphics_start" in m:
        row.update(
            graphics_start_mib=m["graphics_start"] / 2**20,
            graphics_end_mib=m["graphics_end"] / 2**20,
            gfx_compressed_mib=m["graphics_compressed_end"] / 2**20,
            resident_end_mib=m["resident_end"] / 2**20,
            anon_end_mib=m["anonymous_end"] / 2**20,
            main_ms=m["main_cpu_us"] / 1000 if "main_cpu_us" in m else None,
            presenter_ms=m["presenter_cpu_us"] / 1000 if "presenter_cpu_us" in m else None,
            main_us_per_submit=rate(m.get("main_cpu_us", 0), n) if "main_cpu_us" in m else None,
            presenter_us_per_submit=rate(m.get("presenter_cpu_us", 0), n)
            if "presenter_cpu_us" in m
            else None,
        )
    if base["mode"] == "clock":
        assert n and all(t["target"] > 0 for t in calls)
        speed = float(analyze.arg(args, "--speed", 6000))
        error = [
            abs(displacement(t["visual_offset"], ((t["target"] - m["epoch"]) * speed) % 3072))
            for t in calls
        ]
        # Printed monotonic timestamps carry at most one ns of subtraction error.
        assert max(error) < 2e-5
        for key in (
            "estimated_opportunities",
            "target_gaps",
            "target_duplicates",
            "target_irregular",
            "shown_gaps",
            "shown_duplicates",
            "reversed_shows",
            "irregular_shows",
            "worst_gap_ms",
            "zero_despite_timely",
            "late_callbacks",
            "missed_update_pct",
        ):
            row[key] = base[key]
        row["shown_hz"] = p / elapsed
        row["step_errors"] = sum(
            abs(displacement(b["visual_offset"], a["visual_offset"]) - speed / m["hz"]) > 1
            for a, b in zip(shown, shown[1:])
        )
    if "allocator_bytes" in m:
        row.update(
            allocator_kib=sum(m["allocator_bytes"]) / 1024,
            slots_touched=len({x["slot"] for x in trace if x["commit"]}),
        )
    if "--counters" in args:
        for key in ["vertex_us", "fragment_us", "stage_span_us"]:
            assert len(samples[key]) == n
            row[key] = q(samples[key], 50)
            row[key + "_p99"] = q(samples[key], 99)
    if "--replay-motion" not in args:
        return row, [], [], []
    rel = analyze.arg(args, "--replay-motion", None)
    assert rel in ("lab/fixtures/mixed.csv", "lab/fixtures/continuous.csv", "floor/quiet.csv")
    events = gesture.packets(ROOT / rel)
    assert len(events) == m["inputs"]
    if driver == "layer":
        assert not n and not p
        # The virtual transform is inspectable. Do not produce an on-screen
        # score, a GPU duration or a presentation latency for these changes.
        expected = {(t, y, f) for _, t, y, f in events}
        for r in trace:
            if r["input"] - m["epoch"] <= 0.0000015:
                continue
            assert (
                round((r["input"] - m["epoch"]) * 1e6),
                round(r["source_offset"] * 65536),
                int(r["event_flags"]),
            ) in expected
            if not int(r["event_flags"]) & 1:
                assert r["visual_offset"] == r["source_offset"]
        return row, [], [], []
    results, tails = mixed.score_run(m, trace, events)
    starts = wake.judge(
        m, trace, events, expected_starts=5 if rel == "lab/fixtures/continuous.csv" else 4
    )
    # Direct bypass is a property of all attempted frames. Positive reports
    # alone could hide a failed submission that used the wrong input.
    direct = [r for r in calls if int(r["event_flags"]) & 2 and not int(r["event_flags"]) & 1]
    offsets = [abs(displacement(r["source_offset"], r["visual_offset"])) for r in calls]
    row.update(
        direct_changed=sum(r["source_offset"] != r["visual_offset"] for r in direct),
        direct_p95_ms=results["direct_p95_ms"],
        onsets=len(starts),
        onsets_ok=sum(x["success"] for x in starts),
        first_delta=sum(x["first_delta"] for x in starts),
        max_lag=max(offsets, default=None),
        begin_in_warmup=sum(x["warmup_attempts"] for x in starts),
        stops=len(tails),
        stops_exact=results["exact"],
        tail_reverse=results["reversed"],
        tail_ahead=results["ahead"],
        over_one=results["over_one"],
        over_two=results["over_two"],
        tail_steps=results["motion_steps"],
        worst_step=results["peak"],
        gap_ms=results["gap"],
        settle_ms=results["settle"],
    )
    if row["evidence"] == "clear":
        # Labeled counters describe submitted motion parameters only.
        row["changes"] = None
    strokes = []
    if rel == "lab/fixtures/continuous.csv":
        strokes = continuous.sustained(m, trace, events)
        rev = continuous.turn(m, trace, events)
        row.update(
            windows=len(strokes),
            clean=sum(s["clean"] for s in strokes),
            shortfall=sum(s["shortfall"] for s in strokes),
            bad_step=sum(s["bad_step"] for s in strokes),
            turns=rev["observed"],
            first_correct=rev["first_correct"],
            turn_ms=rev["turn_ms"],
        )
    return row, starts, tails, strokes


TOTALS = """submits positive zero unknown changes callbacks missed_calls clean_skips late_calls late_gpu model_changes
direct_changed onsets onsets_ok first_delta begin_in_warmup stops stops_exact tail_reverse tail_ahead over_one
over_two tail_steps windows clean shortfall bad_step turns first_correct retires retire_failed retries retry_limit
published promoted producer_skips first_paint warm_zero warm_positive recolors
estimated_opportunities target_gaps target_duplicates target_irregular shown_gaps shown_duplicates
reversed_shows irregular_shows zero_despite_timely late_callbacks step_errors""".split()
MEDIANS = """app_cpu_pct cpu_ms cpu_us_per_submit cpu_us_per_positive gpu_ms gpu_us_per_submit gpu_us_per_positive
gpu_us_p50 gpu_us_p99 cpu_path_us_p99 draw_us_p99 acquire_us_p99 queue_us_p99 instructions_per_submit
process_mw gpu_mw alt_gpu_mw cpu_mw dram_mw gpu_off_pct gpu_other_pct busy_pct ws_launch_pct
content_kib ca_mib start_mib end_mib peak_mib device_mib direct_p95_ms turn_ms first_paint_ms
paint_template_kib graphics_start_mib graphics_end_mib gfx_compressed_mib resident_end_mib anon_end_mib
main_ms presenter_ms main_us_per_submit presenter_us_per_submit missed_update_pct shown_hz
allocator_kib slots_touched vertex_us fragment_us stage_span_us vertex_us_p99 fragment_us_p99 stage_span_us_p99""".split()
MAXIMA = "max_lag worst_step gap_ms settle_ms worst_gap_ms".split()


def summary(rows, starts):
    groups = defaultdict(list)
    for r in rows:
        groups[r["label"]].append(r)
    records = []
    for label, g in sorted(groups.items()):
        info = dict(label=label, evidence=g[0]["evidence"], runs=len(g))
        for reducer, keys in [(sum, TOTALS), (median, MEDIANS), (max, MAXIMA)]:
            for key in keys:
                values = [x[key] for x in g if x.get(key) is not None]
                if values:
                    info[key] = reducer(values)
        timings = [x["move_ms"] for x in starts if x["label"] == label and x["success"]]
        if timings:
            info.update(onset_ms=median(timings), worst_onset_ms=max(timings))
        info["zero_pct"] = rate(info["zero"] * 100, info["submits"])
        info["min_coverage"] = min(x["energy_coverage"] for x in g)
        records.append(info)
    return records


def process(folder):
    if not __debug__:
        raise RuntimeError("Use Python with assertions enabled.")
    env = json.loads((folder / "environment.json").read_text())
    spec = env["plan"]
    assert sha(folder / "energy.csv") == env["energy_sha256"] and env["meter_status"] == 0
    names = list(spec.get("order", []))
    if not names:
        # Old scan environment was written with sorted keys. Recover the
        # original order from the locked schedule in plan.json.
        names = list(json.loads((ROOT / "floor/plan.json").read_text())[env["suite"]]["cases"])
    assert set(names) == set(spec["cases"]) and len(env["schedule"]) == spec["rounds"]
    timing, grids, links, phase = [], [], [], []
    spans, examples, forecasts = [], [], []
    readings = meter(folder)
    trials, starts, tails, strokes, motion = [], [], [], [], []
    rng = random.Random(spec["seed"])
    last = 0
    for i, block in enumerate(env["schedule"], 1):
        if i % 2:
            rng.shuffle(names)
        else:
            names.reverse()
        assert names == block
        for label in block:
            name = f"{label}-{i:02}"
            m = json.loads((folder / (name + ".json")).read_text())
            assert (
                m["trial"] == name
                and m["iteration"] == i
                and m["label"] == label
                and m["suite"] == env["suite"]
            )
            args = [
                "--seconds",
                str(float(spec["seconds"])),
                "--warmup",
                str(float(spec["warmup"])),
                *shlex.split(spec["base"] + " " + spec["cases"][label]),
            ]
            assert m["args"] == args and m["start"] >= last and m["thermal_state"] < 2
            last = m["end"]
            path = folder / (name + ".csv.gz")
            assert sha(path) == m["trace_sha256"]
            with gzip.open(path, "rt") as stream:
                trace = [{k: float(v) for k, v in x.items()} for x in csv.DictReader(stream)]
            if "--present" in args and args[args.index("--present") + 1] == "grid":
                grids.append(grid_requests(m, trace))
            row, a, b, c = one(m, trace, readings)
            if env["suite"] in ("rail0", "rail1", "sync0", "sync1"):
                links.append(link_health(m, trace, row))
                phase.append(
                    intervals.link_changes(m, trace, row, float(analyze.arg(args, "--speed", 6000)))
                )
                duration, sample = episodes.counts(m, trace, phase[-1])
                spans.extend(duration)
                examples.extend(sample)
                forecasts.extend(feedback.score(m, trace, phase[-1]))
            if "--replay-motion" in args:
                motion.append(trajectory.classify(m, trace, row["driver"]))
            trials.append(row)
            starts.extend(a)
            tails.extend(b)
            strokes.extend(c)
            if c:
                timing.extend(intervals.classify(m, trace, c))
    assert len(trials) == len(list(folder.glob("*-*.json"))) == len(list(folder.glob("*.csv.gz")))
    return {
        k: r
        for k, r in {
            "trials.csv": trials,
            "starts.csv": starts,
            "tails.csv": tails,
            "contact.csv": strokes,
            "intervals.csv": timing,
            "requests.csv": grids,
            "link.csv": links,
            "phase.csv": phase,
            "transitions.csv": intervals.totals(phase),
            "lag-runs.csv": spans,
            "lag-summary.csv": episodes.summary(spans),
            "signals.csv": forecasts,
            "signal-summary.csv": feedback.summary(forecasts),
            "lag-examples.csv": examples,
            "gaps.csv": intervals.totals(timing),
            "motion.csv": motion,
            "summary.csv": summary(trials, starts),
        }.items()
        if r
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    tables = process(args.folder)
    for k, v in tables.items():
        analyze.write_table(args.folder / k, v)
    for r in tables["summary.csv"]:
        print(
            r["label"],
            "positive",
            r["positive"],
            "zero",
            r["zero"],
            "stops",
            r.get("stops_exact"),
            "CPU",
            round(r["app_cpu_pct"], 3),
            "GPU mW",
            round(r["gpu_mw"]),
            "MiB",
            round(r["end_mib"], 2),
        )
