"""Measure identical warm, offscreen scroll passes at a fixed rate. macOS only."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
ORDERS = ("LMWTSP", "TMLPSW")
SEQUENCE = "I" + "I".join(order for pair in ORDERS for order in (pair, pair[::-1])) + "I"
FILES = ("main.m", "Bake.h", "kernels.metal", "build.sh", "run.py")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", choices=("list", "cards"))
    p.add_argument("directory", type=Path)
    p.add_argument("--motion", choices=("fractional", "integer"), default="fractional")
    args = p.parse_args()
    out = args.directory.resolve()
    out.mkdir(parents=True)
    inputs = ["surface/cache/" + x for x in FILES] + [
        "src/Renderer.m",
        "src/Pack.c",
        "src/Metal4.m",
        "lab/energy.m",
        "build/scroll.metallib",
        "build/cache.metallib",
        "build/libscroll.a",
        "build/energy",
        "build/cache",
    ]
    env = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        scene=args.scene,
        motion=args.motion,
        sequence=SEQUENCE,
        sha256={f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in inputs},
    )
    (out / "environment.json").write_text(json.dumps(env, indent=2) + "\n")
    with (out / "energy.csv").open("wb") as samples, (out / "blocks.csv").open("wb") as blocks:
        meter = subprocess.Popen(["build/energy", "--residency"], cwd=ROOT, stdout=samples)
        try:
            time.sleep(0.65)
            if meter.poll() is not None or samples.tell() == 0:
                raise RuntimeError("energy meter unavailable")
            subprocess.run(
                ["build/cache", args.scene, args.motion, SEQUENCE], cwd=ROOT, stdout=blocks, check=True
            )
            if meter.poll() is not None:
                raise RuntimeError("energy meter ended prematurely")
        finally:
            meter.terminate()
            meter.wait()
        if meter.returncode != 0:
            raise RuntimeError("invalid meter exit")


if __name__ == "__main__":
    main()
