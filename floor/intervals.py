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
