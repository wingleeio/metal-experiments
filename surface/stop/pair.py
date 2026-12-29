"""Keep the event stream and display fixed while changing motion, acquisition or cache."""

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import bench
from run import measure, screen


def plan(suite, index, cards, rounds=4, *, source=ROOT / "build/full/main.m", shader=None):
    spec = bench.plan(suite, index, cards, 120, rounds)
    cases = spec["cases"]
    spec["seed"] += 917
    if suite == "clock":
        del cases["surface"]
        cases["private"] = cases["map"] + " --prepaint"
    else:
        # The same filter, geometry, first-paint policy and single-queue
        # limit apply to the new full-drawable comparisons.
        del cases["original"]
        cases["extended"] = cases["map"].replace("settle", "extend")
        cases["private"] = cases["extended"] + " --prepaint"
        cases["worker"] = (
            cases["extended"].replace("--driver split", "--driver demand")
            + " --drawables 2 --submit-on-worker --retry-final"
        )
        cases["surface"] = cases["surface"].replace("settle", "extend")
    spec["patch_sha256"] = measure.sha(HERE.parent / "cache/window.patch")
    spec["bake_sha256"] = measure.sha(HERE.parent / "cache/Bake.h")
    spec["kernel_sha256"] = measure.sha(HERE.parent / "cache/kernels.metal")
    spec["cache_shader"] = shader or measure.sha(ROOT / "build/full/cache.metallib")
    spec["patched_main_sha256"] = measure.sha(source)
    return spec


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=("contact", "mixed", "clock"))
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--cards", action="store_true")
    p.add_argument("--rounds", type=int, default=4)
    a = p.parse_args()
    screen(
        a.suite,
        a.folder.resolve(),
        plan(a.suite, a.screen, a.cards, a.rounds),
        executable=ROOT / "build/full/scroll",
    )
