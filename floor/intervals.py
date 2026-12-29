"""Decompose contact-window gaps. Never infer delivery from the replay schedule."""

from collections import Counter, defaultdict

from score import displacement


def classify(meta, trace, windows):
    out = []
    epoch = meta["epoch"]
    period = 1 / meta["hz"]
    positives = [
        i
        for i, r in enumerate(trace)
        if r["measured"] and r["commit"] and r["shown"] and r["actual"] > 0
    ]
    for w in windows:
        start = epoch + w["begin_s"]
        indices = [i for i in positives if start <= trace[i]["actual"] < start + 0.8]
        row = dict(trial=w["trial"], label=w["label"], leg=w["leg"], pairs=max(0, len(indices) - 1))
        for key in (
            "long short regular gap_zero_between gap_no_zero gap_skip_between "
            "gap_fetch_long gap_submit_regular gap_late_gpu gap_late_present "
            "gap_consecutive gap_gpu_before_previous gap_present_before_previous "
            "gap_both_before_previous gap_consecutive_early gap_regular_input_early "
            "gap_consecutive_with_margin "
            "step_error_regular step_error_irregular regular_error_input_irregular "
            "regular_error_sample_irregular regular_error_sample_regular equal_source "
            "display_nonmonotonic"
        ).split():
            row[key] = 0
        for i, j in zip(indices, indices[1:]):
            a, b = trace[i], trace[j]
            elapsed = (b["actual"] - a["actual"]) / period
            sampled = (b["sampled"] - a["sampled"]) / period
            source = (b["input"] - a["input"]) / period
            d = displacement(b["visual_offset"], a["visual_offset"])
            wrong = abs(d - w["expected_step"]) > 1 + 1 / 65536
            irregular = abs(elapsed - 1) > 0.2
            row["display_nonmonotonic"] += int(elapsed <= 0)
            row["equal_source"] += int(source == 0)
            row["long" if elapsed > 1.2 else "short" if elapsed < 0.8 else "regular"] += 1
            if wrong:
                row["step_error_irregular" if irregular else "step_error_regular"] += 1
                if not irregular:
                    row["regular_error_input_irregular"] += int(abs(source - 1) > 0.2)
                    row[
                        "regular_error_sample_irregular"
                        if abs(sampled - 1) > 0.2
                        else "regular_error_sample_regular"
                    ] += 1
            if elapsed <= 1.2:
                continue
            middle = trace[i + 1 : j]
            zeros = any(r["commit"] and r["shown"] and not r["actual"] for r in middle)
            row["gap_zero_between" if zeros else "gap_no_zero"] += 1
            row["gap_skip_between"] += int(any(not r["commit"] for r in middle))
            row["gap_fetch_long"] += int(b["ready"] - b["fetch"] > 1.2 * period and b["fetch"] > 0)
            row["gap_submit_regular"] += int(abs((b["commit"] - a["commit"]) / period - 1) <= 0.2)
            # These are comparisons in the same monotonic clock domain. Feedback can
            # arrive later. Neither the latch cutoff nor physical scanout is observed.
            prev = a["actual"]
            gpu, call = b["gpu_end"], b["present_end"]
            consecutive = j == i + 1
            early = 0 < gpu <= prev and 0 < call <= prev
            row["gap_consecutive"] += int(consecutive)
            row["gap_gpu_before_previous"] += int(0 < gpu <= prev)
            row["gap_present_before_previous"] += int(0 < call <= prev)
            row["gap_both_before_previous"] += int(early)
            row["gap_consecutive_early"] += int(consecutive and early)
            row["gap_regular_input_early"] += int(consecutive and early and abs(source - 1) <= 0.2)
            row["gap_consecutive_with_margin"] += int(
                consecutive and min(gpu, call) > 0 and max(gpu, call) <= prev + period - 0.001
            )
            row["gap_late_gpu"] += int(
                any(r["target"] > 0 and r["gpu_end"] > r["target"] for r in trace[i + 1 : j + 1])
            )
            row["gap_late_present"] += int(
                any(r["deadline"] > 0 and r["present"] > r["deadline"] for r in trace[i + 1 : j + 1])
            )
        assert len(indices) == w["positive"]
        assert row["long"] + row["short"] == w["irregular"]
        assert row["step_error_regular"] + row["step_error_irregular"] == w["bad_step"]
        out.append(row)
    return out


def totals(rows):
    groups = defaultdict(Counter)
    for r in rows:
        groups[r["label"]].update(
            {k: int(v) for k, v in r.items() if k not in ("label", "trial", "leg")}
        )
    return [dict(label=k, **v) for k, v in sorted(groups.items())]


def link_changes(meta, trace, trial, speed):
    """Where does a constant-velocity animation gain or lose one period of latency?"""
    hz = meta["hz"]
    pos = [
        i
        for i, t in enumerate(trace)
        if t["measured"] and t["commit"] and t["shown"] and t["actual"] > 0
    ]
    row = dict(trial=meta["trial"], label=meta["label"], pairs=max(0, len(pos) - 1))
    for field in (
        "one_late two_plus_late off_phase long short even wrong_step even_wrong wrong_duration "
        "stable lag_grows lag_shrinks upper_transition lower_transition upper_ready_before_previous "
        "lower_one_zero lower_no_zero lower_many_zero lower_bad_step zero_between zero_edge"
    ).split():
        row[field] = 0

    def ticks(dt):
        raw = dt * hz
        n = round(raw)
        return n if abs(raw - n) <= 0.2 else None

    phases = [ticks(trace[i]["actual"] - trace[i]["target"]) for i in pos]
    row["one_late"] = phases.count(1)
    row["two_plus_late"] = sum(p is not None and p >= 2 for p in phases)
    for n, (i, j) in enumerate(zip(pos, pos[1:])):
        a, b = trace[i], trace[j]
        pa, pb = phases[n : n + 2]
        elapsed = b["actual"] - a["actual"]
        actual = ticks(elapsed)
        target = ticks(b["target"] - a["target"])
        dx = displacement(b["visual_offset"], a["visual_offset"])
        wrong = abs(dx - speed / hz) > 1
        row["wrong_step"] += int(wrong)
        row["even_wrong"] += int(wrong and actual == 1)
        row["wrong_duration"] += int(abs(dx - speed * elapsed) > 1)
        row["even" if actual == 1 else "long" if hz * elapsed > 1.2 else "short"] += 1
        zeros = sum(t["shown"] and not t["actual"] for t in trace[i + 1 : j] if t["commit"])
        row["zero_between"] += zeros
        if None in (pa, pb, actual, target):
            row["off_phase"] += 1
            continue
        row["lag_grows" if pb > pa else "lag_shrinks" if pb < pa else "stable"] += 1
        if (pa, pb, target, actual) == (0, 1, 1, 2):
            row["upper_transition"] += 1
            row["upper_ready_before_previous"] += int(
                0 < b["gpu_end"] <= a["actual"] and 0 < b["present_end"] <= a["actual"]
            )
        if (pa, pb, target, actual) == (1, 0, 2, 1):
            row["lower_transition"] += 1
            row[
                "lower_one_zero" if zeros == 1 else "lower_no_zero" if not zeros else "lower_many_zero"
            ] += 1
            row["lower_bad_step"] += int(wrong)
    row["zero_edge"] = trial["zero"] - row["zero_between"]
    assert row["zero_edge"] >= 0 and row["wrong_step"] == trial["step_errors"]
    assert row["short"] + row["long"] + row["even"] == row["pairs"]
    assert row["off_phase"] + row["lag_grows"] + row["lag_shrinks"] + row["stable"] == row["pairs"]
    return row
