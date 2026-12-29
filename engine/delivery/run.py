"""Charge the final GPU reader and adaptive policy in the same processes."""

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

ARMS = "FMKD"
FILES = (
    "PLAN.md",
    "run.py",
    "prepare.py",
    "build.sh",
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
    for k in ARMS:
        baseline = "K" if k in "KD" else "F"
        src = ref / (baseline + ".csv")
        path = folder / (k + ".csv")
        assert sha(path) == meta["images"][k]
        if k == baseline:
            assert path.read_bytes() == src.read_bytes()
            continue
        points = read(path.read_text())
        full = dict(zip(all_dates, read(src.read_text())))
        assert len(full) == 1215 and len(points) == len(actions)
        assert set(full) <= {item[:3] for item in actions}
        for i, (r, a) in enumerate(zip(points, actions)):
            assert int(r["i"]) == i and int(r["q16"]) == a[2]
            if a[:3] in full:
                expected = full[a[:3]]
                assert dict(r, i=expected["i"]) == expected
            else:
                assert not a[2] % 65536 and not int(r["different"]) and not int(r["max_error"])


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
