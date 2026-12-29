"""Use the same owner and shader. Change only how many outputs are produced per command."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.candidate import package as control
from surface.arrival.admission import schedule
from surface.arrival.phase import cover

HERE = Path(__file__).resolve().parent
ARMS = "FQPB"


def payload(d, tapes):
    source = control.payload(d, tapes)
    match = """        if arm in "PB":
            assert meta["checks"]["Q"]["sha256"]==info["sha256"]
"""
    host = addon.host(HERE.name, ARMS, match)
    key = 'Path(name + ".tape")'
    assert host.count(key) == 1
    host = host.replace(key, '(Path("batch")/(name+".tape"))')
    files = addon.files(
        HERE,
        ("PLAN.md", "Run.command", "DMPreview.h", "forecast.c", "Viewport.h", "client.patch"),
        host,
    )
    for k, v in source.items():
        name = "batch/" + Path(k).name
        if name not in files:
            files[name] = v
    return files


def files():
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        _, old = schedule.tape(cover.compile_owner(tmp / "original", "G"))
        _, tapes = control.regenerate(tmp / "new", old)
        return payload(tmp / "new", tapes)


if __name__ == "__main__":
    addon.cli(HERE, files)
