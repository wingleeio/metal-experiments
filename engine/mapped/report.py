"""Rebuild shared texture costs from the four checked Metal outputs."""

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from engine.mapped.run import PARAMS
from engine.delivery import misses, report

PAIRS = ("MC", "DC", "MR", "DR", "CR", "MD")


def verify(folder, ref, write):
    report.verify(folder, ref, write, params=PARAMS, comparisons=PAIRS)
    misses.check(folder, write)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", nargs="?", type=Path, default=HERE / "m5")
    cli.add_argument("--reference", type=Path, default=HERE.parent / "copy/m5")
    cli.add_argument("--write", action="store_true")
    a = cli.parse_args()
    verify(a.output, a.reference, a.write)
