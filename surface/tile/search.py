"""Validate all dispatch shapes, then time matched groups on private textures."""

from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.compact.run import digest, encoded, ROOT, save, sha, INPUTS

HERE = Path(__file__).resolve().parent
BIN = ROOT / "build/tile"
PAGES = ("list", "cards")
SCENES = ("edge", *PAGES)
SHAPES = ((32, 4), (8, 16), (16, 8), (64, 2), (8, 32), (16, 16), (32, 8), (64, 4), (16, 4), (32, 2))
FILES = [f for f in INPUTS if not f.startswith("build/")] + [
    "src/motion.dream",
    "src/dream.assume",
    "surface/compact/load.m",
    *(
        "surface/tile/" + f
        for f in (
            "build.sh",
            "main.m.patch",
            "Metal4.m.patch",
            "Renderer.m.patch",
            "load.m.patch",
            "scroll.dream.patch",
            "Rows.h",
            "rows.metal",
            "Shapes.h",
            "Screen.h",
            "PLAN.md",
            "search.py",
        )
    ),
    *(
        "build/tile/" + f
        for f in (
            "scroll.dream",
            "Renderer.m",
            "Metal4.m",
            "main.m",
            "load.m",
            "libscroll.a",
            "scroll.h",
            "main",
            "load",
            "energy",
            "scroll.metallib",
        )
    ),
]


def reference(scene):
    file = ROOT / "surface/compact/data" / (scene + ".images.csv")
    data = file.read_bytes()
    assert b"short_diff,direct_diff" in data
    return data.replace(b"short_diff,direct_diff", b"direct_diff,row_diff", 1)


def validate(scene, shape, api):
    tape = encoded(scene)
    args = ["--verify", scene] if api == "main" else [scene, "--verify"]
    result = subprocess.run(
        [BIN / api, *args, str(shape)],
        cwd=ROOT,
        input=tape,
        check=True,
        timeout=240,
        stdout=subprocess.PIPE,
        env={**os.environ, "MTL_DEBUG_LAYER": "1"},
    )
    expected = reference(scene)
    assert result.stdout == expected, (scene, shape, api, digest(result.stdout), digest(expected))
    return {
        "scene": scene,
        "shape": shape,
        "api": api,
        "images": len(result.stdout.splitlines()) - 1,
        "sha256": digest(result.stdout),
    }


def environment():
    return dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        source={f: sha(ROOT / f) for f in FILES},
        samples={s: digest(encoded(s)) for s in SCENES},
        shapes=list(SHAPES),
    )


def collect(out):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Use Python assertions, unset MTL_DEBUG_LAYER. Validation runs separately.")
    out.mkdir(parents=True, exist_ok=False)
    info = environment()
    info["images"] = []
    info["timings"] = {}
    save(out / "environment.json", info)
    for shape in range(len(SHAPES)):
        for scene in SCENES:
            info["images"].append(validate(scene, shape, "load"))
            print("Match", shape, scene, flush=True)
            save(out / "environment.json", info)
    for scene in PAGES:
        path = out / (scene + ".csv")
        with path.open("wb") as f:
            subprocess.run(
                [BIN / "load", scene, "--screen", "0"],
                input=encoded(scene),
                cwd=ROOT,
                stdout=f,
                check=True,
                timeout=360,
            )
        info["timings"][scene] = sha(path)
        save(out / "environment.json", info)
        print("Measured", scene, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    collect(p.parse_args().directory.resolve())
