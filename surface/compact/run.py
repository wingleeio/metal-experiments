"""Run the bounded offscreen Metal study. Never create a window or request a drawable."""

import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.compact.inputs import CASES, HERE, ROOT, SIZES, encoded, positions, sha

BIN = ROOT / "build/compact"
ORDERS = ["MLDS", "LSMD", "SDLM", "DMSL"]
INPUTS = [
    "src/scroll.dream",
    "src/scroll.metal",
    "src/Pack.c",
    "src/Pack.h",
    "src/Renderer.h",
    "src/Renderer.m",
    "src/Metal4.h",
    "src/Metal4.m",
    "src/Trace.h",
    "src/Usage.h",
    "lab/energy.m",
    "surface/compact/build.sh",
    "surface/compact/kernels.metal",
    "surface/compact/Dictionary.h",
    "surface/compact/main.m",
    "surface/compact/renderer.patch",
    "surface/compact/inputs.py",
    "surface/compact/run.py",
    "surface/compact/PLAN.md",
    "build/libscroll.a",
    "build/scroll.h",
    "build/compact/test",
    "build/compact/scroll.metallib",
    "build/compact/energy",
]


def plan():
    for j in range(len(ORDERS)):
        for k in (0, 1) if j % 2 == 0 else (1, 0):
            for code in ORDERS[(j + 2 * k) % len(ORDERS)]:
                yield j + 1, ("list", "cards")[k], code


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_images(scene, file):
    _, seq = positions(scene)
    w, h = SIZES[scene]
    reference = None
    if scene != "edge":
        ref = (
            "surface/stop/data/contact0-m5.csv"
            if scene == "list"
            else "surface/baseline/data/cards/pixels-m5.csv"
        )
        with (ROOT / ref).open() as f:
            reference = {int(r["q16"]): r["sha256"] for r in csv.DictReader(f)}
    with file.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(seq)
    hits = 0
    repeated = {}
    for i, (r, (_, q)) in enumerate(zip(rows, seq)):
        assert int(r["i"]) == i and int(r["q16"]) == q and int(r["bytes"]) == w * h * 4
        assert all(int(r[k + "_diff"]) == 0 for k in ("linear", "short", "direct"))
        assert len(bytes.fromhex(r["sha256"])) == 32
        assert repeated.setdefault(q, r["sha256"]) == r["sha256"]
        if reference and q in reference:
            assert reference[q] == r["sha256"]
            hits += 1
    if reference:
        assert hits >= 100
    return dict(
        steps=len(seq),
        reference_matches=hits,
        compared_bytes=3 * len(seq) * w * h * 4,
        sha256=sha(file),
    )


def metadata():
    return dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        system=platform.mac_ver()[0],
        schedule=list(plan()),
        sources={k: sha(ROOT / k) for k in INPUTS},
        positions={k: digest(encoded(k)) for k in SIZES},
        images={},
    )


def save(file, data):
    file.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def run(out):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError(
            "Use Python assertions and disable validation for timing. Pixel validation is set up separately."
        )
    out.mkdir(parents=True, exist_ok=False)
    info = metadata()
    for scene in SIZES:
        file = out / (scene + ".images.csv")
        with file.open("wb") as stream:
            subprocess.run(
                [BIN / "test", "--verify", scene],
                input=encoded(scene),
                env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                stdout=stream,
                cwd=ROOT,
                check=True,
                timeout=150,
            )
        info["images"][scene] = check_images(scene, file)
        print("Checked", scene, info["images"][scene]["steps"], flush=True)
    save(out / "environment.json", info)
    with (out / "energy.csv").open("wb") as f:
        sampler = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            time.sleep(0.75)
            for index, (block, scene, code) in enumerate(plan(), 1):
                if sampler.poll() is not None or f.tell() == 0:
                    raise RuntimeError("Energy meter unavailable")
                trial = f"{scene}-{code}-{block}"
                result = subprocess.run(
                    [BIN / "test", code, scene],
                    input=encoded(scene),
                    stdout=subprocess.PIPE,
                    cwd=ROOT,
                    timeout=40,
                )
                if result.stdout:
                    header, raw = result.stdout.split(b"\n", 1)
                    data = json.loads(header)
                    trace = out / (trial + ".csv.gz")
                    trace.write_bytes(gzip.compress(raw, mtime=0))
                    data.update(
                        trial=trial,
                        index=index,
                        block=block,
                        scene=scene,
                        status=result.returncode,
                        sha256=sha(trace),
                    )
                    save(out / (trial + ".json"), data)
                    print(
                        index, trial, "complete", data["count"], "thermal", data["thermal"], flush=True
                    )
                result.check_returncode()
                if not result.stdout or sampler.poll() is not None:
                    raise RuntimeError("Missing measurement")
            time.sleep(0.4)
        finally:
            sampler.terminate()
            info.update(meter_status=sampler.wait(timeout=5), meter_sha256=sha(out / "energy.csv"))
            save(out / "environment.json", info)
        assert info["meter_status"] == 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    run(p.parse_args().directory.resolve())
