"""Audit local motion at 120 Hz deadlines using the measured CPU, GPU and image records."""

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from lab.recordings import recorded_chips
from surface.arrival.phase.compare import leg_data, table
from surface.arrival.admission.report import read, PERIOD, Q16
from surface.bands.run import displacement

STUDIES = dict(
    views="FVDC",
    columns="FPLB",
    candidate="FTVQ",
    batch="FQPB",
    lean="FQLA",
    entry="FQLA",
    edges="FASD",
    ring="FSRD",
    consume="FPBT",
    contact="FRIL",
    copy="FCHK",
)
BUDGETS = dict(period=PERIOD, ms4=0.004, ms1=0.001)
LAST = 1742


def records(path, checksum=None):
    if checksum:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == checksum
    with path.open() as handle:
        return list(csv.DictReader(handle))


def project(rows):
    """One position and full-frame hash for each distinct rendered pose."""
    result = {}
    for i, r in enumerate(rows):
        q = int(r["q16"])
        assert i == int(r["i"]) and int(r["denominator"]) > 0
        y = (q >> 16) + int(r["numerator"]) / int(r["denominator"])
        assert abs(y - q / Q16) < 0.004
        point = (y, r["sha256"])
        assert result.setdefault(q, point) == point
    return result


def choose(m, frames, budget, last=LAST):
    """Advance only with a completed delivery. Publication order can differ from request order."""
    by_date = {int(r["tick"]): r for r in frames}
    assert len(frames) == len(by_date)
    arrivals = sorted(
        (max(r["end"], r["returned"]), int(r["tick"]), int(r["q16"])) for r in frames if not r["code"]
    )
    i = 0
    shown = target = None
    newest = -1
    for tick in range(min(by_date), last + 1):
        r = by_date.get(tick)
        due = r["due"] if r else m["zero"] + tick * PERIOD
        if r and r["request"]:
            target = int(r["q16"])
        assert target is not None and (not r or int(r["q16"]) == target)
        while i < len(arrivals) and arrivals[i][0] <= due + budget and arrivals[i][1] <= tick:
            _, origin, q = arrivals[i]
            if origin > newest:
                newest, shown = origin, q
            i += 1
        yield tick, target, shown, newest


def check():
    # A newer alias is available first. A late older command never replaces it.
    def row(n, q, cpu, gpu=0, code=0, req=1):
        return dict(tick=n, q16=q, request=req, returned=cpu, end=gpu, code=code, due=n * PERIOD)

    m = dict(zero=0)
    data = [row(0, 0, 0, 0.018), row(1, 1, 0.009), row(3, 2, 0, 0, 2), row(4, 2, 0.041, 0.037, req=0)]
    assert list(choose(m, data, PERIOD, 4)) == [
        (0, 0, None, -1),
        (1, 1, 1, 1),
        (2, 1, 1, 1),
        (3, 2, 1, 1),
        (4, 2, 2, 4),
    ]
    assert list(choose(m, data, 0.004, 4))[-1] == (4, 2, 1, 1)
    # A GPU timestamp alone is insufficient. Exact equality is admissible.
    assert list(choose(m, [row(0, 7, 0.006, 0.003)], 0.004, 1)) == [(0, 7, None, -1), (1, 7, 7, 0)]
    assert list(choose(m, [row(0, 3, 0.004)], 0.004, 0)) == [(0, 3, 3, 0)]


def ceil_tick(us):
    return (us * 120 + 999999) // 1000000


def motion(points, seq, begin, finish, sign):
    """Evaluate between changed hashes. A repeated final image has no trailing hold."""
    active = []
    speeds = []
    for t in range(begin, finish + 1):
        p, q = points[seq[t - 1]], points[seq[t]]
        d = sign * displacement(q[0], p[0])
        speeds.append(d)
        if p[1] != q[1]:
            active.append(t)
    assert active
    gaps = [b - a for a, b in zip(active, active[1:])]
    return dict(
        changes=len(active),
        gap=max(gaps, default=0),
        peak=max(map(abs, speeds)),
        jump=sum(abs(v) > 1.0 for v in speeds),
        reverse=sum(v < -0.004 for v in speeds),
        delta=max(abs(a - b) for a, b in zip(speeds, [*speeds[1:], 0.0])),
    )


def score_end(key, spec, points, target, actual, rows):
    a, b, last, dest, packet, sign = spec
    start = ceil_tick(a)
    stop = min(ceil_tick(b) - 1, LAST)
    end = next(
        int(r["tick"]) for r in rows if r["request"] and r["accepted"] == packet and r["q16"] == dest
    )
    assert start < end <= stop
    assert all(target[t] == dest for t in range(end, stop + 1))
    assert all(actual[t] is not None for t in range(start - 1, stop + 1))
    stable = max((t + 1 for t in range(end, stop + 1) if actual[t] != dest), default=end)
    assert stable <= stop
    want = motion(points, target, start, end, sign)
    got = motion(points, actual, start, stable, sign)
    diff = [t for t in range(start, stable + 1) if points[target[t]][1] != points[actual[t]][1]]
    lost = sum(
        points[target[t]][1] != points[target[t - 1]][1]
        and points[actual[t]][1] == points[actual[t - 1]][1]
        for t in range(start, stable + 1)
    )
    return dict(
        **key,
        begin=start,
        planned=end,
        stable=stable,
        extra_ticks=stable - end,
        diff=len(diff),
        lost=lost,
        max_error_px=max(
            (abs(displacement(points[actual[t]][0], points[target[t]][0])) for t in diff), default=0.0
        ),
        **{"ideal_" + k: v for k, v in want.items()},
        **got,
    )


def trial(folder, meta, trial, points, windows, identity, legs, issues):
    name = "{scenario}-{block}-{arm}".format(**trial)
    p = folder / (name + ".log.gz")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == meta["logs"][name]
    m, frames, _ = read(p)
    requests = {int(r["tick"]): r for r in frames if r["request"]}
    assert len(requests) == 1215 and m["end"] >= m["zero"] + LAST * PERIOD - 3.0e-9
    for label, budget in BUDGETS.items():
        key = dict(**identity, budget=label)
        ideal, visible = {}, {}
        missing = stale = wrong = unavailable = missed = 0
        for t, q, v, at in choose(m, frames, budget):
            ideal[t] = q
            visible[t] = v
            frame = requests.get(t)
            if frame:
                missed += int(
                    bool(frame["code"]) or max(frame["returned"], frame["end"]) > frame["due"] + budget
                )
            if q == v:
                continue
            stale += int(bool(frame))
            if v is not None and points[v][1] == points[q][1]:
                continue
            missing += 1
            wrong += int(bool(frame))
            unavailable += int(v is None)
            if label == "period":
                issues.append(
                    dict(
                        **key,
                        tick=t,
                        request=int(frame["request"]) if frame else 0,
                        ready_tick=at,
                        wanted=q,
                        got=v,
                        err_px=None if v is None else displacement(points[v][0], points[q][0]),
                    )
                )
        if label == "period":
            assert (stale, missed) == (int(trial["behind"]), int(trial["missed"]))
        first = len(legs)
        for width, specs in windows.items():
            for leg, spec in enumerate(specs, 1):
                legs.append(
                    score_end(dict(**key, width=width, leg=leg), spec, points, ideal, visible, frames)
                )
        assert len(legs) == first + 8
        yield dict(
            **key,
            requested=1215,
            missing=missed,
            stale=stale,
            wrong=wrong,
            bad_ticks=missing,
            empty=unavailable,
            dates=len(ideal),
        )


def group(rows, legs):
    runs = defaultdict(list)
    stops = defaultdict(list)
    shared = ("chip", "study", "arm", "scenario", "budget")
    for r in rows:
        runs[tuple(r[k] for k in shared)].append(r)
    for r in legs:
        stops[tuple(r[k] for k in (*shared, "width"))].append(r)
    for spec, batch in runs.items():
        n = 8 if spec[3] == "normal" else 4
        assert sorted(r["block"] for r in batch) == list(range(1, n + 1))
        for w in (250, 400):
            ends = stops[(*spec, w)]
            assert len(ends) == 4 * n
            yield dict(
                **dict(zip(shared, spec)),
                width=w,
                **{
                    k: sum(r[k] for r in batch)
                    for k in ("requested", "missing", "stale", "wrong", "bad_ticks", "empty", "dates")
                },
                legs=len(ends),
                different=sum(r["diff"] > 0 for r in ends),
                lost=sum(r["lost"] for r in ends),
                longer=sum(r["gap"] > r["ideal_gap"] for r in ends),
                slower=sum(r["extra_ticks"] > 0 for r in ends),
                extra_ticks=max(r["extra_ticks"] for r in ends),
                ideal_gap=max(r["ideal_gap"] for r in ends),
                gap=max(r["gap"] for r in ends),
                ideal_peak=max(r["ideal_peak"] for r in ends),
                peak=max(r["peak"] for r in ends),
                ideal_delta=max(r["ideal_delta"] for r in ends),
                delta=max(r["delta"] for r in ends),
                worst_error=max(r["max_error_px"] for r in ends),
                jumps=sum(r["jump"] for r in ends),
                reversed=sum(r["reverse"] for r in ends),
            )


def collect(studies):
    windows = {w: list(leg_data("continuous", w * 1000)) for w in [250, 400]}
    assert all(len(a) == 4 for a in windows.values())
    legs, issues, rows = [], [], []
    for chip in ("m4", "m5"):
        for study in studies:
            if chip not in recorded_chips(study):
                continue
            folder = ROOT / "engine" / study / chip
            env = json.loads((folder / "environment.json").read_bytes())
            assert env["mode"] == "time" and set(env["checks"]) == set(STUDIES[study])
            points = {
                k: project(records(folder / (k + ".csv"), env["checks"][k]["sha256"]))
                for k in STUDIES[study]
            }
            runs = records(folder / "trials.csv")
            assert len(runs) == 48
            for r in runs:
                ident = dict(
                    chip=chip, study=study, arm=r["arm"], scenario=r["scenario"], block=int(r["block"])
                )
                rows.extend(trial(folder, env, r, points[r["arm"]], windows, ident, legs, issues))
    summary = list(group(rows, legs))
    assert len(summary) == sum(len(recorded_chips(s)) for s in studies) * 4 * 2 * 3 * 2
    return {"per_run": rows, "endings": legs, "positions": issues, "summary": summary}


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    a = cli.parse_args()
    check()
    result = collect(STUDIES)
    for name, rows in result.items():
        table(HERE / (name + ".csv"), rows, a.write)
    print(
        "Checked",
        sum(r["requested"] for r in result["per_run"] if r["budget"] == "period"),
        "requests at three cutoffs. Local motion, last 250 ms through rest",
    )
    for r in result["summary"]:
        if (
            r["budget"] == "period"
            and r["width"] == 250
            and r["study"]
            in ("candidate", "batch", "lean", "entry", "edges", "ring", "consume", "contact", "copy")
        ):
            print(
                r["chip"],
                r["study"],
                r["scenario"],
                r["arm"],
                "changed endings",
                r["different"],
                "/",
                r["legs"],
                "peak %.3f px" % r["peak"],
                "late to rest",
                r["slower"],
            )


if __name__ == "__main__":
    main()
