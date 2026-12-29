"""Compare single-slot drawable acquisition policies on a physical display."""

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import bench
from run import measure, screen


def candidates(suite, index, cards, rounds=2, *, source=ROOT / "build/wake/main.m"):
    plan = bench.plan(suite, index, cards, 120, rounds)
    cases = plan["cases"]
    del cases["surface"]
    shared = "--mode glide-map --filter settle --cadence --metal4 --reuse-first"
    if suite == "clock":
        cases.update(
            {
                "double": cases["map"] + " --drawables 2",
                "latency": cases["map"] + " --latency 2",
                "ticket": shared + " --driver ticket",
                "minimum": shared + " --driver ticket --present minimum",
                "target": shared + " --driver ticket --present target",
                "ahead": shared + " --driver ahead",
            }
        )
    else:
        del cases["original"]
        shared += " --confirm-first"
        cases.update(
            {
                "late": cases["map"] + " --take-late",
                "ticket": shared + " --driver ticket",
                "first": shared + " --driver ticket --immediate",
                "ahead": shared + " --driver ahead --immediate",
                "demand": shared + " --driver demand --drawables 2 --submit-on-worker --retry-final",
            }
        )
    plan["seed"] += 124
    plan["patch_sha256"] = measure.sha(HERE / "schedules.patch")
    plan["patched_main_sha256"] = measure.sha(source)
    return plan


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=("clock", "contact"))
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--cards", action="store_true")
    p.add_argument("--rounds", type=int, default=2)
    a = p.parse_args()
    plan = candidates(a.suite, a.screen, a.cards, a.rounds)
    screen(a.suite, a.folder.resolve(), plan, executable=ROOT / "build/wake/scroll")
