"""Join the measured clock and filter patches with the pinned Metal test client."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import images
from surface.arrival.phase import cover
from surface.relay.packets import ROOT

HERE = Path(__file__).resolve().parent
BUILD = ROOT / "build/admit"
ARTIFACTS = (
    "Arrival.h",
    "Events.h",
    "Relay.h",
    "Glide.h",
    "Layer.h",
    "gpu.m",
    "bench.m",
    "check-images",
    "run",
    "scroll.metallib",
)
FILES = list(
    dict.fromkeys(
        [
            *(k for k in images.FILES if not k.startswith("build/arrival/")),
            "surface/arrival/interrupt.py",
            "surface/arrival/report.py",
            "tests/arrival.c",
            "lab/energy.m",
            *(
                "surface/arrival/phase/" + s
                for s in (
                    "prepare.py",
                    "clock.patch",
                    "glide.patch",
                    "relay.patch",
                    "tie.patch",
                    "risk.patch",
                    "compare.py",
                    "cover.py",
                    "check.c",
                    "BOUNDARY.md",
                    "boundary/first.csv",
                    "boundary/second.csv",
                    "boundary/third.csv",
                )
            ),
            *(
                "surface/arrival/admission/" + s
                for s in (
                    "PLAN.md",
                    "build.sh",
                    "source.py",
                    "test.m",
                    "test.c",
                    "Admission.h",
                    "read.patch",
                )
            ),
            *("build/admit/" + arm + "/" + s for arm in "RG" for s in ARTIFACTS),
            "build/admit/energy",
        ]
    )
)

if __name__ == "__main__":
    cover.compile_owner(Path(sys.argv[1]).resolve(), sys.argv[2])
