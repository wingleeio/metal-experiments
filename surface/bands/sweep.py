"""Compare each pixel at every full-pixel scroll origin. This does not measure cost."""

from __future__ import annotations
from pathlib import Path
import subprocess
import os
import argparse
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.bands.run import ROOT, HERE, encode

SCENES = (
    ("C", "cards", 2),
    ("D", "cards", 2),
    ("C", "cards", 1),
    ("D", "cards", 1),
    ("D", "list", 2),
    ("D", "list", 1),
    ("D", "edge", 2),
    ("D", "edge", 1),
)
NAME = {1: "base", 2: "align2", 8: "align8"}


def compile_case(out, step):
    # The first two rules failed. Only build variants in a scratch directory.
    src = (HERE / "Plan.h").read_text()
    expr = "(left + 8u) & ~7u, (x - 1u) & ~7u"
    assert src.count(expr) == 1
    expr2 = {1: "left + 1, x - 1", 2: "(left + 2u) & ~1u, (x - 1u) & ~1u", 8: expr}[step]
    (out / "Plan.h").write_text(src.replace(expr, expr2))
    (out / "Cache.h").write_text(
        (HERE / "Cache.h").read_text().replace("../compact/Dictionary.h", "Dictionary.h")
    )
    host = out / "sweep.m"
    subprocess.run(
        ["patch", "-s", "-o", host, "build/bands/host.m", HERE / "sweep.patch"], check=True, cwd=ROOT
    )
    subprocess.run(
        [
            "xcrun",
            "clang",
            "-O3",
            "-std=gnu11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fobjc-arc",
            "-mmacosx-version-min=26.0",
            "-Ibuild/tile",
            "-Isrc",
            "-Isurface/tile",
            "-Isurface/compact",
            "-Isurface/composition",
            "-framework",
            "CoreText",
            "-framework",
            "AppKit",
            "-framework",
            "Metal",
            "-framework",
            "QuartzCore",
            "-framework",
            "IOSurface",
            host,
            "build/tile/Renderer.m",
            "src/Pack.c",
            "build/tile/Metal4.m",
            "build/tile/libscroll.a",
            "-o",
            out / "scan",
        ],
        cwd=ROOT,
        check=True,
    )


def run(out, history=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    out.mkdir(parents=True, exist_ok=False)
    (out / "scroll.metallib").write_bytes((ROOT / "build/tile/scroll.metallib").read_bytes())
    data = encode((15.0, [(i / 240, i << 16) for i in range(3072)]))
    for step in (1, 2, 8) if history else (8,):
        compile_case(out, step)
        cases = SCENES if step == 8 else SCENES[:2]
        if step == 1:
            cases = (("B", "cards", 2),) + cases
        for arm, scene, scale in cases:
            name = (
                NAME[step]
                + "-"
                + arm
                + ("" if scene == "cards" and scale == 2 else f"audit{scene}{scale}")
                + ".csv"
            )
            result = subprocess.run(
                [out / "scan", arm, "audit", scene, str(scale)],
                input=data,
                env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                timeout=150,
                cwd=ROOT,
                stdout=subprocess.PIPE,
                check=True,
            )
            (out / name).write_bytes(result.stdout)
            expected = HERE / "alignment" / name
            if step == 8:
                assert result.stdout == b"offset,total,x,y,severe\n", name
            print(
                name,
                "3072 positions",
                len(result.stdout.splitlines()) - 1,
                "offsets with errors",
                "archive matches" if result.stdout == expected.read_bytes() else "differs from archive",
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--history", action="store_true", help="Also test the two rejected layouts.")
    a = p.parse_args()
    run(a.folder.resolve(), a.history)
