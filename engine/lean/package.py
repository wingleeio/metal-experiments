"""Build the direct-paint and staged controls from the same guarded input."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.candidate import package as control
from surface.arrival.admission import schedule
from surface.arrival.phase import cover

HERE = Path(__file__).resolve().parent
ARMS = "FQLA"


def payload(d, tapes):
    source = control.payload(d, tapes)
    match = """        if arm in "LA":
            assert meta["checks"]["Q"]["sha256"]==info["sha256"]
"""
    host = addon.host(HERE.name, ARMS, match)
    key = 'Path(name + ".tape")'
    assert host.count(key) == 1
    host = host.replace(key, '(Path("lean")/(name+".tape"))')
    files = addon.files(
        HERE,
        ("PLAN.md", "Run.command", "All.metal", "DirectTest.h", "Viewport.h", "client.patch"),
        host,
    )
    for k, v in source.items():
        name = "lean/" + Path(k).name
        if name not in files:
            files[name] = v
    for name in ("DMViews.h", "DMViews.m"):
        files["lean/" + name] = (HERE.parent / "views" / name).read_bytes()
    for name in ("DMPreview.h", "forecast.c"):
        files["lean/" + name] = (HERE.parent / "batch" / name).read_bytes()
    key = "lean/check.m"
    check = files[key].decode()
    assert check.count("        assert(checks == 714);") == 1
    files[key] = (
        check.replace('#import "DMFilter.h"', '#import "DMFilter.h"\n#import "DirectTest.h"')
        .replace(
            "        assert(checks == 714);",
            "        assert(checks == 714);\n        verifyWorkerPage(page,q);",
        )
        .encode()
    )
    return files


def files():
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        _, old = schedule.tape(cover.compile_owner(tmp / "original", "G"))
        _, tapes = control.regenerate(tmp / "new", old)
        return payload(tmp / "new", tapes)


if __name__ == "__main__":
    addon.cli(HERE, files)
