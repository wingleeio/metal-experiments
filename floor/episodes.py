"""Find runs of one-refresh lag in reported presentations of a clock-driven path."""

from statistics import median
from collections import defaultdict
from score import displacement, q


def counts(meta, trace, phase):
    """Keep every one-refresh run. Count only a specific pair of transitions as complete."""
    hz = meta["hz"]
    trial = meta["trial"]

    def ticks(delta):
        n = round(delta * hz)
        return n if abs(delta * hz - n) <= 0.2 else None

    pos = [
        i
        for i, r in enumerate(trace)
        if r["measured"] and r["commit"] and r["shown"] and r["actual"] > 0
    ]
    shown = [trace[i] for i in pos]
    lag = [ticks(r["actual"] - r["target"]) for r in shown]

    def interval(n, key):
        return ticks(shown[n][key] - shown[n - 1][key])

    def span(n):
        return (lag[n - 1], lag[n], interval(n, "target"), interval(n, "actual"))

    def zeros(n):
        return sum(
            bool(r["commit"] and r["shown"] and r["actual"] == 0)
            for r in trace[pos[n - 1] + 1 : pos[n]]
        )

    runs = []
    example = []
    n = 0
    while n < len(pos):
        if lag[n] != 1:
            n += 1
            continue
        first = n
        while n < len(pos) and lag[n] == 1:
            n += 1
        length = n - first
        up = first > 0 and span(first) == (0, 1, 1, 2)
        down = n < len(pos) and span(n) == (1, 0, 2, 1)
        quiet = all(span(i) == (1, 1, 1, 1) for i in range(first + 1, n))
        paired = up and down
        # Callback time is the earliest the app could learn a result this way.
        # A late handler can arrive out of order. Use the earliest observed one.
        first_feedback = last_feedback = zero_feedback = after_submit = previous_after = None
        if down:
            end = shown[n]
            earlier = shown[first:n]
            missing = [
                r
                for r in trace[pos[n - 1] + 1 : pos[n]]
                if r["commit"] and r["shown"] and r["actual"] == 0
            ]
            assert 0 < end["sampled"] <= end["returned"] and end["present_end"] > 0
            submitted = max(end["returned"], end["present_end"])
            previous_after = int(earlier[-1]["feedback"] > submitted)
            assert all(r["feedback"] > 0 for r in earlier + missing)

            def ms_after_sample(t):
                return (t - end["sampled"]) * 1000

            first_feedback = ms_after_sample(min(r["feedback"] for r in earlier))
            last_feedback = ms_after_sample(earlier[-1]["feedback"])
            if missing:
                report_time = min(r["feedback"] for r in missing)
                zero_feedback = ms_after_sample(report_time)
                after_submit = int(report_time > submitted)
        runs.append(
            dict(
                trial=trial,
                label=meta["label"],
                first_report=int(shown[first]["i"]),
                last_report=int(shown[n - 1]["i"]),
                late_reports=length,
                enters_pause=int(up),
                exits_double_target=int(down),
                both=int(paired),
                regular_inside=int(quiet),
                left_edge=int(first == 0),
                right_edge=int(n == len(pos)),
                ms_to_return=(shown[n]["actual"] - shown[first]["actual"]) * 1000 if paired else None,
                exit_zeros=zeros(n) if down else None,
                earliest_late_feedback_ms=first_feedback,
                preceding_feedback_ms=last_feedback,
                first_zero_feedback_ms=zero_feedback,
                zero_after_return=after_submit,
                previous_after_return=previous_after,
            )
        )
        # First short isolated example within each trial. The distribution above includes all lengths.
        if example or not (
            paired and quiet and length <= 5 and first >= 3 and n + 3 < len(pos) and zeros(n) == 1
        ):
            continue
        if not all(span(j) == (0, 0, 1, 1) for j in (first - 2, first - 1, n + 1, n + 2, n + 3)):
            continue
        for j in range(first - 2, n + 4):
            a, b = shown[j - 1], shown[j]
            example.append(
                dict(
                    trial=trial,
                    label=meta["label"],
                    report=int(b["i"]),
                    prior=int(a["i"]),
                    lag=lag[j],
                    zeros_between=zeros(j),
                    target_ms=(b["target"] - a["target"]) * 1000,
                    actual_ms=(b["actual"] - a["actual"]) * 1000,
                    moved_px=displacement(b["visual_offset"], a["visual_offset"]),
                    gpu_lead_ms=(b["target"] - b["gpu_end"]) * 1000 if b["gpu_end"] else None,
                    submit_margin_ms=(b["deadline"] - b["present_end"]) * 1000
                    if b["present_end"]
                    else None,
                )
            )
    assert sum(r["late_reports"] for r in runs) == phase["one_late"]
    assert sum(r["enters_pause"] for r in runs) == phase["upper_transition"]
    assert sum(r["exits_double_target"] for r in runs) == phase["lower_transition"]
    return runs, example


def summary(runs):
    by_label = defaultdict(list)
    for r in runs:
        by_label[r["label"]].append(r)
    result = []
    groups = sorted(by_label.items())
    if runs:
        groups.append(("pooled", runs))
    for label, rows in groups:
        complete = [r for r in rows if r["both"]]
        exits = [r for r in rows if r["exits_double_target"]]
        zeros = [r for r in exits if r["exit_zeros"]]
        after = [r["first_zero_feedback_ms"] for r in zeros]
        times = [r["ms_to_return"] for r in complete]
        sizes = [r["late_reports"] for r in complete]
        result.append(
            dict(
                label=label,
                runs=len(rows),
                late_reports=sum(r["late_reports"] for r in rows),
                entries=sum(r["enters_pause"] for r in rows),
                exits=sum(r["exits_double_target"] for r in rows),
                edges=sum(bool(r["left_edge"] or r["right_edge"]) for r in rows),
                paired=len(complete),
                regular_inside=sum(r["regular_inside"] for r in complete),
                one_zero_at_exit=sum(r["exit_zeros"] == 1 for r in complete),
                single=sum(n == 1 for n in sizes),
                median_late=median(sizes) if sizes else None,
                p90_late=q(sizes, 90) if sizes else None,
                longest_late=max(sizes, default=None),
                median_ms=median(times) if times else None,
                p90_ms=q(times, 90) if times else None,
                longest_ms=max(times, default=None),
                any_lag_known=sum(r["earliest_late_feedback_ms"] <= 0 for r in exits),
                preceding_known=sum(r["preceding_feedback_ms"] <= 0 for r in exits),
                preceding_after_return=sum(r["previous_after_return"] for r in exits),
                zero_exits=len(zeros),
                zero_known=sum(t <= 0 for t in after),
                zero_after_return=sum(r["zero_after_return"] for r in zeros),
                zero_ms_min=min(after, default=None),
                zero_ms_median=median(after) if after else None,
                zero_ms_max=max(after, default=None),
            )
        )
    return result
