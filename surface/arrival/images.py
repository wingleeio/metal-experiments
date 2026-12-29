"""Capture and verify local compositor samples from the actual sequence of owner calls."""

from __future__ import annotations
import argparse, json, os, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.arrival import clock
from surface.arrival.clock import HERE, ROOT, ARMS
from surface.relay import run, packets
from surface.tile.search import save, sha, digest
from surface.center.report import checked_sources, write_table

OUT = ROOT / "build/arrival"
FILES = list(
    dict.fromkeys(
        [
            *clock.package.SOURCES,
            "surface/relay/paired/package.py",
            "surface/relay/replay.c",
            "surface/relay/packets.py",
            "surface/bands/run.py",
            "lab/fixtures/continuous.csv",
            "lab/fixtures/mixed.csv",
            *(
                "surface/arrival/" + k
                for k in (
                    "Arrival.h",
                    "Events.h",
                    "client.m",
                    "replay.c",
                    "build.sh",
                    "PLAN.md",
                    "clock.py",
                    "images.py",
                )
            ),
            *("build/balance/" + k for k in ("bench.m", "Relay.h", "Layer.h")),
            "build/arrival/client",
            "build/arrival/scroll.metallib",
        ]
    )
)


def schedules():
    for name in ("continuous", "mixed"):
        for delay in (0, 5, 10, 20, 50):
            yield f"{name}-{delay}", 2, clock.timeline(name, delay=delay)
        yield name + "-before", 2, clock.timeline(name, delay=50, where="before")
    for scale in (1, 2):
        yield f"interrupt-{scale}", scale, clock.timeline("interrupt")


def encode(ops):
    return "".join(" ".join(map(str, r)) + "\n" for r in ops).encode("ascii")


def run_one(file, arm, scale, data, collect):
    path = file.with_suffix(".images.csv")
    if collect:
        result = subprocess.run(
            [OUT / "client", arm, str(scale)],
            input=data,
            capture_output=True,
            timeout=450,
            cwd=ROOT,
            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
        )
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            result.check_returncode()
        path.write_bytes(result.stdout)
    return run.driver.read(path), sha(path)


def check(folder, collect=False):
    if not __debug__:
        raise RuntimeError("Use assertions")
    env = folder / "environment.json"
    if collect:
        folder.mkdir(exist_ok=False, parents=True)
        meta = dict(source={k: sha(ROOT / k) for k in FILES}, images={})
    else:
        meta = json.loads(env.read_text())
    checked_sources(meta["source"], FILES)
    capture = {}
    with TemporaryDirectory() as tmp:
        binary = clock.compile_native(Path(tmp))
        tasks = list(schedules())
        records = list(clock.evaluate([v for _, _, v in tasks], binary))
        phases = clock.phases(binary)
        dest = Path(tmp) / "phases.csv"
        write_table(dest, phases)
        if collect:
            (folder / "phases.csv").write_bytes(dest.read_bytes())
        else:
            assert (folder / "phases.csv").read_bytes() == dest.read_bytes()
    for (name, scale, ops), samples in zip(tasks, records):
        payload = encode(ops)
        pics = {}
        for k in ARMS:
            label = f"{name}-{k}"
            data, signature = run_one(folder / label, k, scale, payload, collect)
            pics[k] = data
            ref = pics["J"] if name.endswith("-0") or name.startswith("interrupt") else data
            positions = [(t["tick"] / 120.0, t[k]["q"]) for t in samples]
            quality = run.bands.quality(data, ref, positions, 1531, 961)
            assert quality["max_error"] <= 1 and not quality["hash_differences"], (label, quality)
            output = dict(**quality, sha256=signature, input=digest(payload), scale=scale)
            if collect:
                meta["images"][label] = output
                print(label, len(data), quality["peak_px"], flush=True)
                save(env, meta)
            else:
                assert meta["images"][label] == output, label
        capture[name] = (samples, pics)
    assert len(meta["images"]) == len(capture) * 2
    print(
        sum(v["count"] for v in meta["images"].values()), "composed images", len(phases), "clock cases"
    )
    return capture


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    check(a.folder.resolve(), a.collect)
