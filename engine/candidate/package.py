"""Assemble the shorter guarded ending, immutable views and final compute pass."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.finish import build
from surface.arrival import clock
from surface.arrival.admission import schedule
from surface.arrival.phase import cover

HERE = Path(__file__).resolve().parent
SOURCES = (
    "PLAN.md",
    "All.metal",
    "DMFilter.h",
    "DMFilter.m",
    "DMFilter.metal",
    "check.m",
    "Viewport.h",
    "client.patch",
    "Run.command",
)
ARMS = "FTVQ"


def regenerate(folder, tapes):
    # The script still asks for every original date. The earlier terminal
    # response changes only positions for which an explicit end is already known.
    binary = build.build(folder, "bounded")
    points = next(clock.evaluate([clock.timeline("continuous")], binary))
    adjusted = {}
    for label, tape in tapes.items():
        sequence = []
        samples = iter(points)
        changed = []
        duplicates = 0
        previous = None
        flags = 0
        for instr in tape:
            if instr[0]:
                flags = instr[5]
                sequence.append(instr)
                continue
            point = next(samples)
            r = point["R"]
            assert instr[1] == point["tick"] and instr[3] == r["accepted"]
            assert instr[2] or not r["call"]
            if r["q"] != instr[4]:
                assert flags & 5 == 5
                changed.append(instr[1])
            if instr[2]:
                duplicates += int(previous == (r["accepted"], r["q"]) and not r["pending"])
                previous = (r["accepted"], r["q"])
            sequence.append((*instr[:4], r["q"], *instr[5:]))
        assert next(samples, None) is None and len(changed) == 8 and duplicates == 2
        adjusted[label] = sequence
    return points, adjusted


def payload(folder, tapes):
    match = """        if arm in "TQ":
            assert meta["checks"][{"T":"F","Q":"V"}[arm]]["sha256"]==info["sha256"]
"""
    s = addon.host(HERE.name, ARMS, match)
    key = 'Path(name + ".tape")'
    assert s.count(key) == 1
    s = s.replace(key, '(Path("candidate") / (name + ".tape"))')
    result = addon.files(HERE, SOURCES, s)
    for name in ("DMViews.m", "DMViews.h", "DMViews.metal"):
        view_sources = HERE.parent / "views"
        if name in ("DMViews.h", "DMViews.m"):
            view_sources /= "recorded"
        result["candidate/" + name] = (view_sources / name).read_bytes()
    for name in ("Relay.h", "Glide.h", "DMFinish.h"):
        result["candidate/" + name] = (folder / name).read_bytes()
    for key, data in tapes.items():
        result[f"candidate/{key}.tape"] = schedule.encode(data)
    return result


def files():
    with TemporaryDirectory() as d:
        tmp = Path(d)
        _, old = schedule.tape(cover.compile_owner(tmp / "original", "G"))
        _, tapes = regenerate(tmp / "new", old)
        return payload(tmp / "new", tapes)


if __name__ == "__main__":
    addon.cli(HERE, files)
