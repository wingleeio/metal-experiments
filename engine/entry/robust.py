"""Held-out sample clocks and six sets of app interruptions on the native input handler."""

import argparse
from pathlib import Path
from random import Random
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.entry import motion
from engine.entry.build import generate, HERE
from engine.finish import shifted
from surface.arrival import interrupt, clock
from surface.arrival.phase import compare


def groups(final):
    yield from shifted.plans()
    cases = [("fifth", 4273985), ("sixth", 7314397)]
    if final:
        cases.append(("seventh", 6204089))
    for label, seed in cases:
        rng = Random(seed)
        phases = rng.sample(range(8333), 8)
        yield label, rng.sample(range(-5000, 6001), 5), False, phases


def verify(write, final):
    mode = "carry" if final else "both"
    directory = HERE / "confirmed" if final else HERE
    if write:
        directory.mkdir(exist_ok=True)
    if not __debug__:
        raise RuntimeError("Run with assertions.")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        clients = {"R": generate(root / "base", "base"), "entry": generate(root / "change", mode)}
        for binary in clients.values():
            interrupt.exercise(binary)
        phases = Random(109714).sample(range(1, 8333), 32)
        tests = [(scene, phase) for scene in ("continuous", "mixed") for phase in phases]
        fresh = []
        for x in range(0, len(tests), 4):
            sample = tests[x : x + 4]
            traces = [clock.timeline(scene, phase) for scene, phase in sample]
            a, b = [clock.evaluate(traces, exe) for exe in clients.values()]
            for (scene, phase), old, new in zip(sample, a, b):
                for rule, series in zip(("base", mode), (old, new)):
                    fresh.extend(motion.evaluate(series, old, scene, phase, rule, []))
        compare.table(directory / "phases.csv", fresh, write)
        print("Scored", len(fresh), "uninterrupted endings across shifted phases", flush=True)
        stats = []
        all_changes = []
        for group, offsets, middle, phases in groups(final):
            scores = compare.held(clients, offsets, middle, True, dict.fromkeys(clients, "R"), phases)
            base = [r for r in scores if r["arm"] == "R"]
            changed = [r for r in scores if r["arm"] == "entry"]
            assert len(base) == len(changed) == 1280
            for trial in changed:
                trial.update(group=group)
            all_changes.extend(changed)
            for method, subset in (("bounded", base), ("entry", changed)):
                stats.append(shifted.metrics(group, method, subset))
            print(
                group,
                *(
                    stats[-1][k]
                    for k in ("earlier", "later", "longer_hold", "new_large", "wide_new", "reverse")
                ),
                flush=True,
            )
        stats.append(shifted.metrics("all", "entry", all_changes))
        compare.table(directory / "pauses.csv", all_changes, write)
        compare.table(directory / "sensitivity.csv", stats, write)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--final", action="store_true")
    options = cli.parse_args()
    verify(options.write, options.final)
