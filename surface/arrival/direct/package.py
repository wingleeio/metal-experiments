"""Package the direct and local-compositor arms with the same scheduled input."""

from __future__ import annotations
from pathlib import Path
import argparse, sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from surface.relay.paired import package as base
from surface.relay.packets import ROOT
from surface.tile.search import digest, sha

HERE = Path(__file__).resolve().parent
SOURCES = [
    *(k for k in base.SOURCES if k != "surface/replica/bench.patch"),
    "src/scroll.metal",
    "surface/arrival/Arrival.h",
    "surface/arrival/Events.h",
    "surface/arrival/admission/Admission.h",
    "surface/arrival/admission/test.m",
    *(f"surface/arrival/phase/{k}.patch" for k in ("clock", "glide", "relay", "risk", "tie")),
    *(
        "surface/arrival/direct/" + s
        for s in (
            "Direct.h",
            "Coordinates.h",
            "page.metal",
            "host.py",
            "build.sh",
            "test.c",
            "client.patch",
            "PLAN.md",
        )
    ),
    "build/direct/direct.metallib",
]


def files(tapes, include_build=True):
    data = {k: (ROOT / k).read_bytes() for k in SOURCES if include_build or not k.startswith("build/")}
    data["Check.command"] = (HERE / "Check.command").read_bytes()
    for k, raw in tapes.items():
        data[k + ".tape"] = schedule.encode(raw)
    return data


def build(folder):
    with TemporaryDirectory() as tmp:
        _, tapes = schedule.tape(cover.compile_owner(Path(tmp) / "owner", "G"))
    data = files(tapes)
    folder.mkdir(parents=True, exist_ok=False)
    for name, b in data.items():
        p = folder / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    (folder / "Check.command").chmod(0o755)
    manifest = folder / "KIT.sha256"
    manifest.write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(manifest), folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder.resolve())
