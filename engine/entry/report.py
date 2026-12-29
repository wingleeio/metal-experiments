"""Verify the revised motion and the exact same four rendering clients."""

from pathlib import Path
from functools import partial
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as audit
from engine.entry import package
from engine.lean.report import DEPTH, PAIRS
from engine.views.report import cli
from surface.tile.search import sha
from surface.arrival.direct.report import readcsv


def images(folder, m, tapes, reference):
    # The prior trial shares the scene, display dates and inputs. Require
    # identical images for every position in common, including fractions.
    yield from audit.images(folder, m, tapes, None, package.ARMS, DEPTH, 801)
    if reference is None:
        return
    control = json.loads((reference / "environment.json").read_text())
    assert control["machine"] == m["machine"]
    for arm in package.ARMS:
        file = reference / (arm + ".csv")
        assert sha(file) == control["checks"][arm]["sha256"]
        old = readcsv(file)
        new = readcsv(folder / file.name)
        known = {r["q16"]: r["sha256"] for r in old}
        assert len(old) == len(new) == 1215
        assert sum(a["q16"] != b["q16"] for a, b in zip(old, new)) == 112
        for r in new:
            if r["q16"] in known:
                assert known[r["q16"]] == r["sha256"]


if __name__ == "__main__":
    cli(
        package.HERE,
        kit=package,
        verify_images=images,
        trajectory=package.trajectory,
        readers="QLA",
        writers="QLA",
        pairs=PAIRS,
        extra=audit.control.score,
        reference_root=package.HERE.parent / "lean",
        preview="A",
        check_preview=partial(
            audit.price, depth=DEPTH, autonomous=True, owner=partial(package.generate, mode="carry")
        ),
    )
