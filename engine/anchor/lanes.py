"""Keep exactly the original blocked callbacks. Vary only the service of input."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.arrival import clock
from surface.arrival.phase import compare


def split(control, paused):
    slots = {r[1]: r for r in paused if not r[0]}
    result = [s if s[0] else slots[s[1]] for s in control]
    assert [r for r in paused if not r[0]] == [r for r in result if not r[0]]
    assert [r for r in control if r[0]] == [r for r in result if r[0]]
    assert len(result) == len(control) == len(paused)
    return result


def plans(scene, phase=0, shift=None):
    control = clock.timeline(scene, phase)
    yield "control", 0, control
    for d in (5, 10, 20, 50):
        linked = (
            clock.timeline(scene, phase, d)
            if shift is None
            else compare.shifted(scene, phase, d, shift)
        )
        yield "linked", d, linked
        yield "split", d, split(control, linked)
    if shift is None:
        yield "before", 50, clock.timeline(scene, phase, 50, "before")
