"""Direct versus staged preparation. Reconstruct all scratch-image hits."""

from functools import partial
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as audit
from engine.lean import package
from engine.views.report import cli

DEPTH = dict(F=0, Q=0, L=0, A=1)
PAIRS = ("QL", "LA", "FQ", "FL", "FA", "QA")

if __name__ == "__main__":
    cli(
        package.HERE,
        kit=package,
        verify_images=partial(audit.images, arms=package.ARMS, depth=DEPTH),
        trajectory=partial(audit.trajectory, kit=package),
        readers="QLA",
        writers="QLA",
        pairs=PAIRS,
        extra=audit.control.score,
        reference_root=package.HERE.parent / "candidate",
        preview="A",
        check_preview=partial(audit.price, depth=DEPTH, autonomous=True),
    )
