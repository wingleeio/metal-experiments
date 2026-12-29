"""Reconcile all six momentum sections with measured CPU and GPU availability."""

from pathlib import Path
import argparse
import csv
import json
import sys
from itertools import groupby
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.entry.build import HERE
from lab.playout.report import records, project, choose, read, PERIOD, ceil_tick, LAST
from surface.relay.packets import script
from surface.bands.run import displacement
from surface.arrival.phase.compare import table
from surface.tile.search import sha


def runs():
    events = script("continuous")
    for momentum, group in groupby(enumerate(events), lambda pair: pair[1][3] & 1):
        if not momentum:
            continue
        packets = list(group)
        i, first = packets[0]
        j, last = packets[-1]
        end = ceil_tick(events[j + 1][0]) if j + 1 < len(events) else LAST + 1
        yield ceil_tick(first[0]), end, i + 1, j + 1, int(bool(last[3] & 4))


def delta(points, seq, t):
    return displacement(points[seq[t]][0], points[seq[t - 1]][0])


def measurements(points, seq, dates):
    # Include the transition from the final contact velocity. A new touch
    # ends a section, so it does not count against the momentum filter.
    peak = total = square = 0.0
    for start, end, *_ in dates:
        v = delta(points, seq, start - 1)
        for t in range(start, end):
            d = delta(points, seq, t)
            a = abs(d - v)
            total += a
            square += a * a
            peak = max(a, peak)
            v = d
    return dict(peak=peak, variation=total, square=square)


def delayed(timeline):
    previous = None
    for t, r in sorted(timeline.items()):
        if not int(r["q16"]) % 65536:
            continue
        if previous is not None and t - previous >= 120:
            yield t, previous
        previous = t


def one(folder, env, item, points, key, dates, first, sections):
    group, n, k = key["scenario"], key["block"], key["arm"]
    name = f"{group}-{n}-{k}"
    file = folder / (name + ".log.gz")
    assert sha(file) == env["logs"][name]
    meta, frames, events = read(file)
    timeline = {int(r["tick"]): r for r in frames if r["request"]}
    assert len(timeline) == 1215 and len(events) == 1129
    target, available = {}, {}
    for t, desired, got, _ in choose(meta, frames, PERIOD):
        target[t], available[t] = desired, got
    missed = [
        t for t, r in timeline.items() if r["code"] or max(r["returned"], r["end"]) > r["due"] + PERIOD
    ]
    assert len(missed) == int(item["missed"])
    candidates = list(delayed(timeline))
    for t, previous in candidates:
        r = timeline[t]

        def micro(field):
            return (r[field] - r["due"]) * 1e6 if r[field] else ""

        first.append(
            dict(
                **key,
                tick=t,
                previous=previous,
                silent_ticks=t - previous - 1,
                skipped=int(bool(r["code"])),
                late=int(t in missed),
                entry_us=micro("entry"),
                returned_us=micro("returned"),
                start_us=micro("start"),
                end_us=micro("end"),
            )
        )
    totals = dict(
        **key,
        misses=len(missed),
        first=len(candidates),
        first_missed=sum(t in missed for t, _ in candidates),
        ideal=0,
        changed=0,
        held=0,
        wrong=0,
    )
    for i, spec in enumerate(dates, 1):
        start, end, begin_packet, end_packet, ended = spec
        assert all(t in target and available[t] is not None for t in range(start - 2, end))

        def image(seq, t):
            return points[seq[t]][1]

        moves = [t for t in range(start, end) if image(target, t) != image(target, t - 1)]
        real = [t for t in range(start, end) if image(available, t) != image(available, t - 1)]
        losses = sum(t not in real for t in moves)
        different = sum(image(target, t) != image(available, t) for t in range(start, end))
        ideal = measurements(points, target, [spec])
        seen = measurements(points, available, [spec])
        counts = dict(ideal=len(moves), changed=len(real), held=losses, wrong=different)
        sections.append(
            dict(
                **key,
                part=i,
                start=start,
                end=end,
                first_packet=begin_packet,
                final_packet=end_packet,
                ended=ended,
                **counts,
                **{"ideal_" + k: v for k, v in ideal.items()},
                **seen,
            )
        )
        for field, value in counts.items():
            totals[field] += value
    for field, trajectory in (("intended_", target), ("", available)):
        totals.update({field + k: v for k, v in measurements(points, trajectory, dates).items()})
    return totals


def check(write):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    dates = list(runs())
    assert len(dates) == 6
    first = []
    sections = []
    trials = []
    summary = []
    keys = ("chip", "study", "scenario", "arm")
    for chip in ("m4", "m5"):
        for study in ("lean", "entry"):
            folder = HERE.parent / study / chip
            env = json.loads((folder / "environment.json").read_bytes())
            rows = records(folder / "trials.csv")
            for k in "FQLA":
                points = project(records(folder / (k + ".csv"), env["checks"][k]["sha256"]))
                for scenario in ("normal", "stress"):
                    key = dict(zip(keys, (chip, study, scenario, k)))
                    runs_for_method = []
                    for r in rows:
                        if r["arm"] != k or r["scenario"] != scenario:
                            continue
                        trial = one(
                            folder,
                            env,
                            r,
                            points,
                            dict(**key, block=int(r["block"])),
                            dates,
                            first,
                            sections,
                        )
                        trials.append(trial)
                        runs_for_method.append(trial)
                    group = runs_for_method
                    assert len(group) == (8 if scenario == "normal" else 4)
                    totals = {
                        n: sum(r[n] for r in group)
                        for n in (
                            "misses",
                            "first",
                            "first_missed",
                            "ideal",
                            "changed",
                            "held",
                            "wrong",
                        )
                    }
                    medians = {n: median(r[n] for r in group) for n in ("peak", "variation", "square")}
                    intended = {n: group[0][n] for n in group[0] if n.startswith("intended_")}
                    assert all(all(r[n] == v for n, v in intended.items()) for r in group)
                    summary.append(
                        dict(
                            **key,
                            runs=len(group),
                            **totals,
                            **intended,
                            **medians,
                            worst_peak=max(r["peak"] for r in group),
                            worst_change=max(r["variation"] for r in group),
                        )
                    )
    assert len(trials) == 192 and len(sections) == 6 * 192
    for name, rows in (("first", first), ("sections", sections), ("paths", trials), ("costs", summary)):
        table(HERE / "confirmed" / (name + ".csv"), rows, write)
    for r in summary:
        if r["arm"] == "A":
            print(
                *(r[k] for k in keys),
                "holds",
                r["held"],
                "variation",
                round(r["variation"], 2),
                "peak",
                round(r["peak"], 3),
                "max",
                round(r["worst_peak"], 3),
                "late after pause",
                r["first_missed"],
                "/",
                r["first"],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    check(parser.parse_args().write)
