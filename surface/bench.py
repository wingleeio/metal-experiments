#!/usr/bin/env python3
"""Matched native Metal and retained scrolling measurements on a visible desktop."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "floor"))
from run import screen

PATHS = {
    "original": "--driver split --mode retained",
    "glide": "--driver split --mode glide-linear --filter paced --metal4",
    "map": "--driver split --mode glide-map --filter settle --cadence --metal4 --reuse-first",
    "surface": "--driver surface --mode glide-map --filter settle",
}

SUITES = {
    # seconds, warmup, rounds, order seed, workload
    "contact": (13, 2, 6, 19137, "--input replay --replay-motion lab/fixtures/continuous.csv"),
    "clock": (7, 1.5, 6, 28631, "--input clock --speed 1375"),
    "mixed": (8, 2, 4, 61991, "--input replay --replay-motion lab/fixtures/mixed.csv"),
    "idle": (6, 2, 2, 40487, "--input static"),
}


def plan(suite, index, cards, hz=120, rounds=None):
    seconds, warmup, default, seed, workload = SUITES[suite]
    if suite == "contact" and hz != 120:
        raise ValueError("Use 120 Hz for the fixed contact windows.")
    shape = "--cards --width 1531 --height 961" if cards else "--width 1440 --height 900"
    paths = {}
    for label, flags in PATHS.items():
        if suite == "clock" and label == "original":
            # Integer scrolling cannot reproduce this fractional clock.
            continue
        if label in {"map", "surface"} and suite != "clock":
            flags += " --confirm-first"
        paths[label] = flags
    return dict(
        rounds=default if rounds is None else rounds,
        warmup=warmup,
        seconds=seconds,
        seed=seed + 7 * index + int(cards),
        base=f"{workload} --screen {index} {shape} --hz {hz}",
        cases=paths,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=SUITES)
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--cards", action="store_true")
    p.add_argument("--hz", type=int, default=120)
    p.add_argument("--rounds", type=int)
    a = p.parse_args()
    if a.rounds is not None and a.rounds < 1:
        p.error("Choose at least one complete block.")
    screen(a.suite, a.folder.resolve(), plan(a.suite, a.screen, a.cards, a.hz, a.rounds))
