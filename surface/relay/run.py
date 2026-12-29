"""Local-compositor image comparison and balanced, offscreen energy trials."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.center.run import driver, sha, digest, ROOT, bands
from surface.relay import packets
from surface.replica.package import SOURCES
from surface.relay.packets import HERE, encode

TEST = ROOT / "build/relay/test"
ARMS = "BH"
PHASES = (0, 4, 2, 6, 1, 5, 3, 7)
FILES = [
    *SOURCES,
    "build/tile/energy",
    "surface/composition/run.py",
    "surface/bands/run.py",
    "surface/center/report.py",
    "lab/fixtures/continuous.csv",
    "lab/fixtures/mixed.csv",
    "src/Glide.h",
    *(
        "surface/relay/" + s
        for s in (
            "PLAN.md",
            "GEOMETRY.md",
            "Pages.h",
            "run.py",
            "Relay.h",
            "Layer.h",
            "packets.py",
            "bench.patch",
            "build.sh",
            "replay.c",
        )
    ),
    "build/relay/bench.m",
    "build/relay/test",
    "build/relay/scroll.metallib",
]
FILES = list(dict.fromkeys(FILES))


def schedule():
    for b, phase in enumerate(PHASES, 1):
        for key in "BH" if b % 4 in (1, 0) else "HB":
            yield b, key, phase


def inputs():
    samples = packets.selected([("continuous-0", list(packets.grid("continuous")))])["continuous-0"]
    body = packets.active(samples)
    return {k: packets.tape(body, k) for k in ARMS}


def extract(folder, label, arm, tape, collect=False, scale=2):
    base = folder / f"{label}{arm}"
    images = base.with_suffix(".images.csv")
    log = base.with_suffix(".layout")
    blob = encode(tape)
    if collect:
        result = subprocess.run(
            [TEST, arm, "audit", "cards", str(scale)],
            input=blob,
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
            timeout=240,
        )
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            result.check_returncode()
        images.write_bytes(result.stdout)
        specs = [s for s in result.stderr.decode().splitlines() if s.startswith("width ")]
        assert len(specs) == 1
        log.write_text(specs[0] + "\n")
    return driver.read(images), dict(
        **bands.layout(log.read_text().strip(), 1531, 0),
        tape=digest(blob),
        sha256=sha(images),
        scale=scale,
    )


def pair(folder, label, tapes, collect=False, scale=2):
    rows = {}
    summary = {}
    same = packets.simple(tapes["B"]) == packets.simple(tapes["H"])
    for k, tape in tapes.items():
        items, extra = extract(folder, label, k, tape, collect, scale)
        rows[k] = items
        _, positions = packets.simple(tape)
        quality = bands.quality(items, rows["B"] if same else items, positions, 1531, 961)
        assert quality["max_error"] <= 1, (label, k, quality)
        quality.update(**extra)
        summary[k] = quality
        if collect:
            print(
                label or "main",
                k,
                len(items),
                quality["hash_differences"],
                quality["peak_px"],
                flush=True,
            )
    assert summary["B"]["bytes"] == summary["H"]["bytes"]
    return summary, rows


def verify_images(folder, tapes, collect=False):
    summary, _ = pair(folder, "", tapes, collect)
    assert packets.simple(tapes["H"]) == packets.simple(tapes["B"])
    return summary


@contextmanager
def selected():
    replace = {
        "FILES": FILES,
        "TEST": TEST,
        "inputs": inputs,
        "verify_images": verify_images,
        "schedule": schedule,
        "encode": encode,
    }
    old = {k: getattr(driver, k) for k in replace}
    try:
        for k, v in replace.items():
            setattr(driver, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(driver, k, v)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--images-only", action="store_true")
    a = p.parse_args()
    with selected():
        driver.run(a.folder.resolve(), a.images_only)
