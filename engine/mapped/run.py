"""Run adaptive Metal writers and two shared-memory producers, offscreen only."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from engine.merge import measure
from engine.lane import collect as previous
from engine.lane.report import prepare, read
from engine.lane.collect import sha

ARMS = "MDRC"
FILES = (
    "PLAN.md",
    "run.py",
    "prepare.py",
    "build.sh",
    "DMMappedWrite.h",
    "ClientMapped.h",
    "stream.patch",
    "../shared/Worker.h",
    "../shared/DMDictionary.h",
    "../delivery/prepare.py",
    "../merge/prepare.py",
    "../merge/DMRate.h",
    "../merge/measure.py",
    "../lane/Run.m",
    "../lane/DMWindow.h",
    "../lane/collect.py",
    "../contact/stalls.py",
)


def plan():
    for group, b, phase, k in previous.plan():
        yield [group, b, phase, ARMS[previous.ARMS.index(k)]]


def images(folder, meta, tape, ref):
    dates, _, _ = prepare(tape)
    all_dates = [(t, i, q) for t, i, q, _ in dates]
    actions = measure.policy(tape)
    assert len(actions) == 1217
    assert (folder / "C.csv").read_bytes() == (folder / "R.csv").read_bytes()
    for k in ARMS:
        src = ref / ("K.csv" if k == "D" else "F.csv")
        path = folder / (k + ".csv")
        assert sha(path) == meta["images"][k]
        points = read(path.read_text())
        full = dict(zip(all_dates, read(src.read_text())))
        assert len(full) == 1215 and len(points) == len(actions)
        assert set(full) <= {item[:3] for item in actions}
        poses = {}
        for i, (r, a) in enumerate(zip(points, actions)):
            q = a[2]
            assert int(r["i"]) == i and int(r["q16"]) == q
            delta = int(r["numerator"]) / int(r["denominator"])
            assert abs(delta - (q & 65535) / 65536) < 0.004
            assert 0 <= int(r["max_error"]) <= 1
            assert poses.setdefault(q, (q >> 16) + delta) == (q >> 16) + delta
            if not q % 65536:
                assert not int(r["different"]) and not int(r["max_error"])
            if a[:3] in full and (k in "MD" or not q % 65536):
                expected = full[a[:3]]
                assert dict(r, i=expected["i"]) == expected
            if a[:3] not in full:
                assert not q % 65536
        order = [poses[q] for q in sorted(poses)]
        assert order == sorted(order)


PARAMS = dict(here=HERE, files=FILES, family="copy", arms=ARMS, plan=plan, validate=images)

if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kit", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reference", type=Path, default=HERE.parent / "copy/m5")
    cli.add_argument("--audit-only", action="store_true")
    a = cli.parse_args()
    measure.collect(a.kit, a.output, a.reference, a.audit_only, **PARAMS)
