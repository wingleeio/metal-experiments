"""Reproduce the short-impulse boundary test and its independent timing offsets."""

from __future__ import annotations

import argparse, subprocess, sys
from random import Random
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock, interrupt
from surface.arrival.phase import compare, prepare
from surface.arrival.phase.prepare import HERE, ROOT

ARMS = "RPDCE"
PAIRS = dict(R="R", P="R", D="P", C="P", E="D")
OTHER = (-4000, -2000, -250, 1000, 3000)


def compile_owner(folder, arm):
    if arm not in "CEFG":
        return prepare.native(folder, arm)
    prepare.prepare(folder, dict(C="P", E="D", F="P", G="D")[arm])
    if arm in "FG":
        arrival = folder / "Arrival.h"
        prior = folder / "before.h"
        arrival.rename(prior)
        prepare.package.modify(arrival, prior, HERE / "tie.patch")
    relay = folder / "Relay.h"
    old = folder / "uncovered.h"
    relay.rename(old)
    prepare.package.modify(relay, old, HERE / ("cover.patch" if arm in "CE" else "risk.patch"))
    flags = ["cc", "-std=c11", "-O3", "-Wall", "-Wextra", "-Werror", f"-I{folder}"]
    binary = folder / "replay"
    for src in (HERE / "check.c", ROOT / "tests/arrival.c", folder / "replay.c"):
        subprocess.run([*flags, src, "-lm", "-o", binary], check=True)
        if src.name != "replay.c":
            subprocess.run([binary], check=True, capture_output=True)
    return binary


def compare_all(folder, write=False, boundary=False):
    arms = "RFG" if boundary else ARMS
    refs = dict.fromkeys(arms, "R") if boundary else PAIRS
    if not __debug__:
        raise RuntimeError("Use assertions")
    if write:
        folder.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        bins = {k: compile_owner(Path(d) / k, k) for k in arms}
        phase = []
        for k in "FG" if boundary else "CE":
            b = bins[k]
            interrupt.exercise(b)
            checks = clock.phases(b)
            phase.extend(dict(arm=k, **r) for r in checks)
            print(k, checks[0], checks[1], flush=True)
        compare.table(folder / "phases.csv", phase, write)
        sets = [(False, "first", compare.OFFSETS, None), (True, "second", OTHER, None)]
        if boundary:
            rng = Random(482107)
            phases = rng.sample(range(8333), 8)
            sets.append((False, "third", rng.sample(range(-5000, 6001), 5), phases))
        for second, name, offsets, phases in sets:
            rows = compare.held(bins, offsets, second, True, refs, phases)
            compare.table(folder / (name + ".csv"), rows, write)
            scores = list(compare.totals(rows, arms))
            for result in scores:
                selected = [
                    r
                    for r in rows
                    if r["arm"] == result["arm"] and result["script"] in ("all", r["name"])
                ]
                for key in ("wide_large", "wide_reverse", "wide_new_large"):
                    result[key] = sum(r[key] for r in selected)
                for key in ("wide_hold", "wide_peak_px"):
                    result[key] = max(r[key] for r in selected)
                if result["script"] == "all":
                    print(
                        name,
                        result["arm"],
                        *(
                            result[k]
                            for k in "on_time faster slower large new_large max_peak_px wide_large wide_new_large wide_peak_px wide_reverse".split()
                        ),
                        flush=True,
                    )
            compare.table(folder / (name + "-summary.csv"), scores, write)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=None)
    p.add_argument("--write", action="store_true")
    p.add_argument("--boundary", action="store_true")
    args = p.parse_args()
    out = args.folder or HERE / ("boundary" if args.boundary else "coverage")
    compare_all(out, args.write, args.boundary)
