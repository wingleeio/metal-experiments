"""Compare every momentum sample, including crossings of the speed threshold."""

from pathlib import Path
import argparse, sys
from tempfile import TemporaryDirectory
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.entry.build import generate, HERE, RULES
from surface.arrival.phase.compare import leg_data, table
from surface.arrival import clock
from surface.relay.packets import ONE, script
from surface.bands.run import displacement


def steps(positions, start, last):
    return [displacement(positions[t] / ONE, positions[t - 1] / ONE) for t in range(start, last + 1)]


def evaluate(samples, baseline, scene, phase, mode, poses):
    events = script(scene)
    current = {s["tick"]: s["R"] for s in samples}
    target = {t: events[r["accepted"] - 1][2] for t, r in current.items()}
    q = {t: r["q"] for t, r in current.items()}
    base = {s["tick"]: s["R"]["q"] for s in baseline}
    assert set(q) == set(base)
    for t, v in current.items():
        if not events[v["accepted"] - 1][3] & 1:
            assert q[t] == base[t] == target[t]
    period = clock.TICK

    def tick(d):
        return ((d - phase) * clock.HZ + period - 1) // period

    for i, (a, b, _, destination, ident, sign) in enumerate(leg_data(scene, 10**9), 1):
        start = tick(a)
        limit = min(tick(b) - 1, max(q))
        assert min(q) <= start - 2 and q[limit] == destination
        last = max(t for t in range(start, limit + 1) if q[t] != destination) + 1
        old = max(t for t in range(start, limit + 1) if base[t] != destination) + 1
        errors = [sign * displacement(target[t] / ONE, q[t] / ONE) for t in range(start, last + 1)]
        assert min(errors) >= -1 / ONE and max(errors) <= 3.5 + 1 / ONE
        v = steps(q, start - 1, last) + [0.0]
        assert all(x * sign >= 0 for x in v[1:])
        accel = [abs(x - y) for x, y in zip(v, v[1:])]
        for t in range(start, last + 1):
            if mode == "base" or base[t] != q[t]:
                poses.append(
                    dict(
                        scene=scene,
                        phase=phase,
                        mode=mode,
                        leg=i,
                        tick=t,
                        packet=current[t]["accepted"],
                        target=target[t],
                        q16=q[t],
                        prior=base[t],
                        step=v[t - start + 1],
                    )
                )
        yield dict(
            scene=scene,
            phase=phase,
            mode=mode,
            leg=i,
            start=start,
            stop=last,
            added=last - old,
            ticks=last - start + 1,
            changed=sum(q[t] != base[t] for t in range(start, max(last, old) + 1)),
            fraction=sum(q[t] % ONE != 0 for t in range(start, last + 1)),
            held=v[1:].count(0.0) - 1,
            lag=max(errors),
            mean_lag=mean(errors),
            max_change=max(accel),
            total_change=sum(accel),
            squared=sum(x * x for x in accel),
            **{
                f"diff{ms}": sum(
                    q[t] != base[t]
                    for t in range(tick(list(leg_data(scene, ms * 1000))[i - 1][0]), max(last, old) + 1)
                )
                for ms in (250, 400)
            },
        )


def run(tmp, plans, modes, poses):
    out = []
    groups = [clock.timeline(scene, phase=phase) for scene, phase in plans]
    for mode in modes:
        exe = generate(tmp / mode, mode)
        traces = list(clock.evaluate(groups, exe))
        if mode == "base":
            baseline = traces
        for (scene, phase), a, b in zip(plans, traces, baseline):
            out.extend(evaluate(a, b, scene, phase, mode, poses))
    return out


def main():
    if not __debug__:
        raise ValueError("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    opt = p.parse_args()
    poses = []
    with TemporaryDirectory() as tmp:
        rows = run(Path(tmp), [("continuous", 0)], RULES, poses)
    for mode in RULES:
        group = [r for r in rows if r["mode"] == mode]
        print(mode, "max", max(r["max_change"] for r in group))
        print(
            *(
                f"{name}={sum(r[name] for r in group):.3f}"
                for name in ("total_change", "squared", "held", "fraction", "diff400", "added")
            )
        )
    table(HERE / "explore.csv", rows, opt.write)
    table(HERE / "poses.csv", poses, opt.write)


if __name__ == "__main__":
    main()
