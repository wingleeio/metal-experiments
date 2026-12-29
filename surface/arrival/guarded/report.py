"""Audit the guarded handler under the same power rules as its predecessor."""

from pathlib import Path
import argparse, sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.power import report
from surface.arrival.guarded import package


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path, nargs="*")
    p.add_argument("--reference", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    folders = args.folders or [package.HERE / k for k in ("m4", "m5")]
    signatures = [
        report.verify(folder.resolve(), args.write, args.reference, guarded=package)
        for folder in folders
    ]
    assert len(set(signatures)) == 1
