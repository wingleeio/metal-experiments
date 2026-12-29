"""Bundle only the offscreen test, pinned Dream objects, shaders and synthetic schedules."""

from __future__ import annotations
import argparse
from pathlib import Path
import shutil
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.tile import rank, confirm
from surface.tile.search import SCENES, HERE, ROOT, digest, sha
from surface.finish import cost

SOURCES = [
    "src/Pack.c",
    "src/Pack.h",
    "src/Renderer.h",
    "src/Trace.h",
    "src/Metal4.h",
    "src/Usage.h",
    "lab/energy.m",
    "surface/tile/Rows.h",
    "surface/tile/Shapes.h",
    "surface/compact/Dictionary.h",
    *(
        "build/tile/" + p
        for p in ("scroll.h", "libscroll.a", "scroll.metallib", "main.m", "Renderer.m", "Metal4.m")
    ),
]
PORTABLE = {"surface/tile/Check.command": "Check.command", "surface/tile/portable.py": "portable.py"}


def plan(screen, folder=None):
    pick = rank.verify(screen)
    tapes = confirm.sequences()
    items = list(confirm.images(tapes, pick, False))
    files = {}
    for item in items:
        arm, scene = item["arm"], item["scene"]
        tape = rank.positions(scene) if scene == "edge" else tapes[scene, arm]
        name = f"{scene}-{arm}"
        encoded = cost.encode(tape)
        files[name] = digest(encoded)
        if folder:
            (folder / "inputs" / (name + ".txt")).write_bytes(encoded)
    return dict(
        pick=pick,
        variants={a: confirm.variant(pick, a) for a in "ABC"},
        sources=SOURCES,
        schedule=list(confirm.plan()),
        images=items,
        tapes=files,
    )


def encode(data):
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("ascii")


def build(folder, screen):
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "inputs").mkdir()
    info = plan(screen, folder)
    for source, destination in {**{p: p for p in SOURCES}, **PORTABLE}.items():
        dest = folder / destination
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / source, dest)
    (folder / "Check.command").chmod(0o755)
    (folder / "plan.json").write_bytes(encode(info))
    (folder / "README.md").write_text(
        """# Metal texture checks for Apple silicon

Run §./Check.command§ from this directory on macOS 26+ with the command line tools. It links locally and compares all output bytes. No window or display link is created. Use §--quick§ for a single pass of the chosen kernel against the three reference paths.

§./Check.command --time§ adds 36 timed processes, about nine minutes on AC power. It samples device-wide energy counters and writes results to a fresh directory. A is the original map, B changes the kernel at the same positions and C also applies the five-period taper to small terminal corrections. The inputs are scripted positions, without personal data. The program never captures gestures.

The code and analysis live in [metal-experiments](https://github.com/wingleeio/metal-experiments/tree/main/surface/tile).
""".replace("§", chr(96))
    )
    hashes = sorted((str(f.relative_to(folder)), sha(f)) for f in folder.rglob("*") if f.is_file())
    (folder / "KIT.sha256").write_text("".join(f"{h}  {name}\n" for name, h in hashes))
    print("Kit", sha(folder / "KIT.sha256"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--screen", type=Path, default=HERE / "screen")
    a = p.parse_args()
    build(a.out, a.screen)
