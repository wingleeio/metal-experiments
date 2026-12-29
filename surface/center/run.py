"""Six paths through a two-slot local compositor, with timestamps on every GPU command."""

from __future__ import annotations
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.bands import run as bands
from surface.bands.run import driver, encode, ROOT, sha, digest, SIZES, confirm, positions

HERE = Path(__file__).resolve().parent
TEST = ROOT / "build/center/test"
ARMS = "ABCDEF"
PHASES = (0, 6, 3, 9, 1, 7, 4, 10, 2, 8, 5, 11)
LIMIT = dict(A=0, B=0, C=2, D=4, E=2, F=4)
SWEEPS = (("E", "cards"), ("F", "cards"), ("F", "list"), ("F", "edge"))
FILES = list(
    dict.fromkeys(
        [
            *(k for k in bands.FILES if not k.startswith("build/bands/")),
            *(
                "surface/center/" + s
                for s in (
                    "PLAN.md",
                    "NEAREST.md",
                    "Center.h",
                    "MeasuredQueue.h",
                    "bench.m",
                    "build.sh",
                    "run.py",
                )
            ),
            "build/center/test",
            "build/center/scroll.metallib",
            *(
                "surface/bands/data/" + name + ".images.csv"
                for name in (
                    "integer-2-A",
                    "cards-2-B",
                    "cards-2-C",
                    "cards-2-D",
                    "edge-2-B",
                    "edge-2-D",
                    "list-2-B",
                    "list-2-D",
                )
            ),
        ]
    )
)


def schedule():
    orders = ["".join(ARMS[(k + i) % 6] for i in (0, 1, 5, 2, 4, 3)) for k in range(6)]
    for b, (phase, order) in enumerate(zip(PHASES, orders + orders[::-1]), 1):
        for key in order:
            yield b, key, phase


def inputs():
    t = bands.inputs()
    return {k: t["A"] if k == "A" else t["B"] for k in ARMS}


def command(arm, mode, scene, scale, tape):
    result = subprocess.run(
        [TEST, arm, mode, scene, str(scale)],
        cwd=ROOT,
        input=encode(tape),
        env={**os.environ, "MTL_DEBUG_LAYER": "1"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=240,
    )
    if result.returncode:
        sys.stderr.buffer.write(result.stderr)
        result.check_returncode()
    lines = [s for s in result.stderr.decode().splitlines() if s.startswith("width ")]
    assert len(lines) == int(arm != "A")
    return result.stdout, lines


def verify_images(folder, tapes, collect=False):
    result = {}
    checks = [("cards", key, tapes[key]) for key in ARMS]
    for name, tape in (("list", confirm.sequences()["list", "C"]), ("edge", positions("edge"))):
        checks.append((name, "F", tape))
    for scene, key, tape in checks:
        label = key if scene == "cards" else scene
        width, height = SIZES[scene]
        target = folder / (label + ".images.csv")
        log = folder / (label + ".layout")
        if collect:
            images, shapes = command(key, "audit", scene, 2, tape)
            target.write_bytes(images)
            if shapes:
                log.write_text(shapes[0] + "\n")
        data = driver.read(target)
        selected = {"E": "C", "F": "D"}.get(key, key)
        base = "integer" if key == "A" else scene
        comparison = "A" if key == "A" else "B"

        def archived(arm):
            return driver.read(bands.HERE / f"data/{base}-2-{arm}.images.csv")

        quality = bands.quality(data, archived(comparison), tape[1], width, height)
        match = bands.quality(data, archived(selected), tape[1], width, height)
        if key not in "EF":
            assert not match["hash_differences"], (key, match)
        if key != "A":
            quality.update(bands.layout(log.read_text().strip(), width, LIMIT[key]))
        quality.update(
            prior_difference=match["hash_differences"],
            prior_spread=match["max_pair_px"],
            sha256=sha(target),
            tape=digest(encode(tape)),
        )
        result[label] = quality
        if collect:
            print(
                "images",
                label,
                quality["count"],
                quality["hash_differences"],
                quality["peak_px"],
                flush=True,
            )
    assert all(result[k]["spans"] == result[m]["spans"] for k, m in ("CE", "DF"))
    sweep = (15.0, [(i / 240, i << 16) for i in range(3072)])
    for key, scene in SWEEPS:
        width, height = SIZES[scene]
        for scale in (1, 2):
            label = f"{key}-{scene}-{scale}"
            path = folder / (label + ".sweep.csv")
            if collect:
                out, shapes = command(key, "sweep", scene, scale, sweep)
                assert len(shapes) == 1
                path.write_bytes(out)
            assert path.read_text() == f"{width},{height},{scale},3072,0\n"
            result[label] = sha(path)
            if collect:
                print("sweep", label, 3072, flush=True)
    return result


@contextmanager
def selected():
    # Reuse precisely the prior process and sampling protocol.
    original = driver.FILES, driver.TEST, driver.inputs, driver.verify_images, driver.schedule
    try:
        driver.FILES, driver.TEST, driver.inputs, driver.verify_images, driver.schedule = (
            FILES,
            TEST,
            inputs,
            verify_images,
            schedule,
        )
        yield
    finally:
        driver.FILES, driver.TEST, driver.inputs, driver.verify_images, driver.schedule = original


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--images-only", action="store_true")
    a = p.parse_args()
    with selected():
        driver.run(a.folder.resolve(), a.images_only)
