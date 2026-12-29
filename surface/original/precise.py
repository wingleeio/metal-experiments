"""Repeat the four-way study with one-shot absolute timers for the recorded commit times."""

from __future__ import annotations
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.original import report, run

EXTRA = [
    "surface/original/PRECISE.md",
    "surface/original/precise.patch",
    "surface/original/precise.sh",
    "surface/original/precise.py",
    "build/precise/main.m",
    "build/precise/test",
    "build/precise/scroll.metallib",
]


@contextmanager
def clock_variant():
    """Select a new executable without editing the archived measurement driver."""
    before = run.BENCH, run.FILES
    try:
        run.BENCH = run.ROOT / "build/precise/test"
        run.FILES = [*run.FILES, *EXTRA]
        yield
    finally:
        run.BENCH, run.FILES = before


def check(folder, measure=False, write=False):
    with clock_variant():
        if measure:
            run.run(folder)
        result = report.verify(folder, measure or write)
        for label in "BCD":
            name = label + ".images.csv"
            assert (folder / name).read_bytes() == (run.HERE / "data" / name).read_bytes()
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=run.HERE / "precise")
    parser.add_argument("--measure", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    print(json.dumps(check(args.folder.resolve(), args.measure, args.write), sort_keys=True))
