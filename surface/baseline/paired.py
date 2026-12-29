"""Compare the original and new launch paths on each screen, using identical replay input."""

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from surface import bench, report
from surface.stop import positions
from analyze import write_table

VIEWPORTS = ("original", "extended")


def design(screen, rounds=4):
    spec = bench.plan("contact", screen, False, 120, rounds)
    old = spec["cases"]
    spec["cases"] = {
        "original": old["original"],
        "extended": old["map"].replace("settle", "extend"),
        "surface": old["surface"].replace("settle", "extend"),
    }
    spec["seed"] += 1297
    return spec


def sequences(folder):
    return list(positions.extract(folder, VIEWPORTS, False))


def readback(folder, path):
    return positions.images(sequences(folder), path, VIEWPORTS, 1440, 900)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--rounds", type=int, default=4)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--offsets", action="store_true")
    g.add_argument("--readback", type=Path)
    g.add_argument("--report", action="store_true")
    a = p.parse_args()
    if a.offsets:
        print(*positions.offsets(sequences(a.folder)), sep="\n")
    elif a.readback:
        for name, records in readback(a.folder, a.readback).items():
            write_table(a.folder / name, records)
    else:
        if not a.report:
            bench.screen("contact", a.folder.resolve(), design(a.screen, a.rounds))
        report.generate(a.folder)
