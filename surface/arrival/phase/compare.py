"""Compare causal owners across held-out pauses, shifted input phases and uninterrupted movement."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import sys
import statistics as st

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock, interrupt
from surface.arrival.phase import prepare
from surface.arrival.phase.prepare import ARMS, HERE
from surface.center.report import write_table
from surface.relay import packets
from surface.relay.stress import windows
from surface.bands.run import displacement

OFFSETS = (-3000, -1000, 500, 2000, 5000)


def shifted(name, phase, delay, offset):
    gate = clock.gates
    delta = offset * clock.HZ

    def shifted_gate(*args):
        return [(a + delta, b + delta) for a, b in gate(*args)]

    with patch.object(clock, "gates", shifted_gate):
        return clock.timeline(name, phase=phase, delay=delay)


def leg_data(name, start_us=250000):
    events = packets.script(name)
    for a, b, last, dest in windows(events):
        q = round(dest * packets.ONE)
        (i,) = [i for i, (d, _, x, f) in enumerate(events, 1) if a <= d < b and f & 5 == 5 and x == q]
        before = next(r[2] for r in reversed(events[:i]) if r[2] != q)
        sign = 1 if displacement(dest, before / packets.ONE) > 0 else -1
        if start_us != 250000:
            onset = max(index for index in range(i) if not events[index][3] & 1) + 1
            last_move = max(
                index for index in range(onset, i) if events[index][2] != events[index - 1][2]
            )
            a = max(events[onset][0], events[last_move][0] - start_us)
        yield a, b, last, q, i, sign


def leg(samples, spec, phase):
    a, b, last, q, ident, direction = spec

    def ceil_tick(us):
        return ((us - phase) * clock.HZ + clock.TICK - 1) // clock.TICK

    first = samples[0]["tick"]
    zone = samples[ceil_tick(a) - first : ceil_tick(b) - first]
    end = [s for s in zone if s["R"]["accepted"] == ident]
    tick = next(s["tick"] for s in end if s["R"]["q"] == q and not s["R"]["pending"])
    assert all(s["R"]["q"] == q and not s["R"]["pending"] for s in zone if s["tick"] >= tick)
    assert tick >= ceil_tick(last)
    seq = samples[ceil_tick(a) - first - 1 : tick - first + 1]
    steps = []
    for prev, s in zip(seq, seq[1:]):
        dy = displacement(s["R"]["q"] / packets.ONE, prev["R"]["q"] / packets.ONE)
        steps.append((s["tick"], direction * dy))
    assert steps and steps[-1][0] == tick
    deltas = [v for t, v in steps]
    tail = [v for _, v in steps if v != 0.0]
    assert tail
    after = [v for t, v in steps if t >= ceil_tick(last)]
    to_rest = [*deltas, 0.0]
    ticks = [t for t, v in steps if v]
    holds = max((b - a - 1 for a, b in zip(ticks, ticks[1:])), default=0)
    score = dict(
        tick=tick,
        elapsed_ms=(tick * clock.TICK / clock.HZ + phase - last) / 1000.0,
        peak_px=max(map(abs, deltas)),
        last_px=tail[-1],
        ending_peak_px=max(map(abs, after)),
        max_change_px=max(abs(x - y) for x, y in zip(to_rest, to_rest[1:])),
        max_hold=holds,
        reverse=sum(v < 0 for v in deltas),
        large=sum(abs(v) > 1.0 for v in deltas),
    )
    return score, dict(steps)


def held(bins, offsets=OFFSETS, half=False, wider=False, references=None, phases=None):
    if references is None:
        references = {"R": "R", "P": "R", "D": "P"}
    rows = []
    for name in packets.FIXTURES:
        specs = list(leg_data(name))
        assert len(specs) == 4
        broad = list(leg_data(name, 400000)) if wider else []
        for phase in phases or [(8333 * (2 * i + int(half)) // 16) for i in range(8)]:
            baseline = next(clock.evaluate([clock.timeline(name, phase)], bins["R"]))
            expected = [leg(baseline, s, phase)[0]["tick"] for s in specs]
            for offset in offsets:
                gaps = packets.GAPS[1:]
                cases = [shifted(name, phase, g, offset) for g in gaps]
                clients = {k: list(clock.evaluate(cases, binary)) for k, binary in bins.items()}
                for j, g in enumerate(gaps):
                    for index, spec in enumerate(specs):
                        scores = {k: leg(v[j], spec, phase) for k, v in clients.items()}
                        if wider:
                            extra = {k: leg(v[j], broad[index], phase) for k, v in clients.items()}
                        for k, (item, steps) in scores.items():
                            prior = references[k]
                            older, before = scores[prior]
                            rows.append(
                                dict(
                                    name=name,
                                    phase_us=phase,
                                    shift_us=offset,
                                    delay_ms=g,
                                    leg=index + 1,
                                    arm=k,
                                    normal=expected[index],
                                    added=item["tick"] - expected[index],
                                    **item,
                                    prior=prior,
                                    delta=item["tick"] - older["tick"],
                                    new_large=sum(
                                        abs(y) > 1 and abs(before.get(t, 0.0)) <= 1
                                        for t, y in steps.items()
                                    ),
                                    higher_last=int(item["last_px"] > older["last_px"]),
                                    higher_peak=int(item["peak_px"] > older["peak_px"]),
                                    higher_change=int(item["max_change_px"] > older["max_change_px"]),
                                    longer_hold=int(item["max_hold"] > older["max_hold"]),
                                )
                            )
                            if wider:
                                expanded, moves = extra[k]
                                old = extra[prior][1]
                                record = rows[-1]
                                record.update(
                                    wide_large=expanded["large"],
                                    wide_peak_px=expanded["peak_px"],
                                    wide_reverse=expanded["reverse"],
                                    wide_hold=expanded["max_hold"],
                                    wide_new_large=sum(
                                        abs(y) > 1 and abs(old.get(t, 0.0)) <= 1
                                        for t, y in moves.items()
                                    ),
                                )
    assert len(rows) == len(bins) * len(offsets) * 256
    return rows


def totals(rows, arms=ARMS):
    for arm in arms:
        for script in ("all", *packets.FIXTURES):
            group = [r for r in rows if r["arm"] == arm and (r["name"] == script or script == "all")]
            if not group:
                continue

            def values(key):
                return [r[key] for r in group]

            times = sorted(values("elapsed_ms"))
            yield dict(
                arm=arm,
                script=script,
                n=len(group),
                on_time=sum(v <= 0 for v in values("added")),
                early=sum(v < 0 for v in values("added")),
                faster=sum(v < 0 for v in values("delta")),
                slower=sum(v > 0 for v in values("delta")),
                periods=sum(values("delta")),
                median_ms=st.median(times),
                p95_ms=times[(95 * len(times) - 1) // 100],
                max_ms=max(times),
                **{
                    k: sum(values(k))
                    for k in (
                        "reverse",
                        "large",
                        "new_large",
                        "higher_last",
                        "higher_peak",
                        "higher_change",
                        "longer_hold",
                    )
                },
                **{
                    "max_" + k: max(values(k))
                    for k in ("peak_px", "last_px", "ending_peak_px", "max_change_px", "max_hold")
                },
            )


def table(path, rows, write):
    with TemporaryDirectory() as td:
        p = Path(td) / path.name
        write_table(p, rows)
        if write:
            path.write_bytes(p.read_bytes())
        else:
            assert path.read_bytes() == p.read_bytes(), path


def check(folder, write=False):
    if not __debug__:
        raise RuntimeError("Use assertions")
    if write:
        folder.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        bins = {k: prepare.native(Path(d) / k, k) for k in ARMS}
        baseline = []
        for k, binary in bins.items():
            interrupt.exercise(binary)
            phases = clock.phases(binary)
            baseline.extend(dict(arm=k, **r) for r in phases)
        table(folder / "phases.csv", baseline, write)
        rows = held(bins)
        table(folder / "held.csv", rows, write)
        summary = list(totals(rows))
        table(folder / "held-summary.csv", summary, write)
        for r in summary:
            if r["script"] == "all":
                print(r)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    check(a.folder, a.write)
