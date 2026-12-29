"""Apply the confirmed cadence rule to the same four single-paint clients."""

from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.entry.build import HERE, generate
from engine.lean import package as paint
from surface.arrival import clock
from surface.arrival.admission import schedule
from surface.arrival.phase import cover

ARMS = paint.ARMS
CLIENT_PATCH = paint.HERE / "client.patch"


def trajectory(base, original):
    folder = base.parent / "cadence"
    binary = generate(folder, "carry")
    points = next(clock.evaluate([clock.timeline("continuous")], binary))
    _, before = paint.control.regenerate(base.parent / "prior", original)
    tapes = {}
    for name, ops in before.items():
        positions = iter(points)
        checked = []
        changed = []
        flags = 0
        for op in ops:
            if op[0]:
                flags = op[5]
                checked.append(op)
                continue
            state = next(positions)
            r = state["R"]
            assert op[1] == state["tick"] and op[3] == r["accepted"]
            assert op[2] or not r["call"]
            if r["q"] != op[4]:
                assert flags & 1 and not flags & 4 and op[2]
                changed.append(op[1])
            checked.append((*op[:4], r["q"], *op[5:]))
        assert next(positions, None) is None and changed
        assert len(checked) == len(ops)
        tapes[name] = checked
    files = {}
    for key, data in paint.payload(folder, tapes).items():
        local = Path(key).name
        if local in ("Run.command", "host.py"):
            data = (
                re.sub(rb"\blean\b", b"entry", data)
                .replace(b"LEAN.sha256", b"ENTRY.sha256")
                .replace(b"-Ilean", b"-Ientry")
            )
            assert b"lean" not in data.lower()
        files["entry/" + local] = data
    for name in ("PLAN.md", "RULE.md", "DMEntry.h", "DMCadence.h"):
        files["entry/" + name] = (HERE / name).read_bytes()
    for name in ("Glide.h", "Relay.h"):
        (base / name).write_bytes(files["entry/" + name])
    return points, tapes, files


def files():
    with TemporaryDirectory() as temp:
        base = Path(temp) / "base"
        _, original = schedule.tape(cover.compile_owner(base, "G"))
        return trajectory(base, original)[2]


if __name__ == "__main__":
    addon.cli(HERE, files)
