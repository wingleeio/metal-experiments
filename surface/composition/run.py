"""Measure both foreground and local composition, with fixed input schedules."""

from __future__ import annotations
import argparse
import csv
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.original import run as baseline
from surface.tile.search import BIN, ROOT, save, sha, environment, digest
from surface.finish.cost import encode

HERE = Path(__file__).resolve().parent
TEST = ROOT / "build/composition/test"
PHASES = (0, 4, 2, 6, 1, 5, 3, 7)
FILES = [
    *(key for key in baseline.FILES if not key.startswith("build/original")),
    "src/Surface.h",
    "surface/original/data/B.images.csv",
    "surface/original/data/D.images.csv",
    *("surface/composition/" + key for key in ("PLAN.md", "host.m", "Timing.h", "build.sh", "run.py")),
    "build/composition/test",
    "build/composition/scroll.metallib",
]


def inputs():
    d = baseline.sequences()
    return {"A": d["A"], "B": d["A"], "C": d["D"], "D": d["D"]}


def schedule():
    for block, arm in baseline.plan():
        yield block, arm, PHASES[block - 1]


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def verify_images(folder, tapes, collect=False):
    check = {}
    for arm, tape in tapes.items():
        path = folder / (arm + ".images.csv")
        if collect:
            with path.open("wb") as f:
                subprocess.run(
                    [TEST, arm, "audit"],
                    cwd=ROOT,
                    input=encode(tape),
                    stdout=f,
                    env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                    check=True,
                    timeout=240,
                )
        key = "B" if arm in "AB" else "D"
        ref = read(baseline.HERE / "data" / (key + ".images.csv"))
        rows = read(path)
        assert len(rows) == len(ref) == len(tape[1])
        worst = 0.0
        unmatched = 0
        byte = 0
        for i, (r, (_, q), match) in enumerate(zip(rows, tape[1], ref)):
            assert i == int(r["i"]) == int(match["i"]) and q == int(r["q16"]) == int(match["q16"])
            assert len(bytes.fromhex(r["sha256"])) == 32
            frac = (q % 65536) / 65536.0
            error = int(r["max_error"])
            assert 0 <= error <= (2 if frac else 0) and 0 <= int(r["different"]) <= 1531 * 961 * 4, (
                arm,
                i,
                r,
            )
            assert int(r["denominator"]) > 0 and bool(error) == bool(int(r["different"]))
            byte = max(byte, error)
            delta = abs(int(r["numerator"]) / int(r["denominator"]) - frac)
            assert delta <= 0.004, (arm, i, delta)
            worst = max(delta, worst)
            if r["sha256"] != match["sha256"]:
                assert arm == "D" and frac, (arm, i, r, match)
                unmatched += 1
        check[arm] = dict(
            count=len(rows),
            different_from_compute=unmatched,
            peak_px=worst,
            max_error=byte,
            last=rows[-1]["sha256"],
            sha256=sha(path),
        )
    return check


def run(folder, only_images=False):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Use assertions and disable the debug layer for timing.")
    folder.mkdir(parents=True, exist_ok=False)
    tapes = inputs()
    info = environment()
    info.update(
        source={k: sha(ROOT / k) for k in FILES},
        order=list(schedule()),
        positions={k: digest(encode(v)) for k, v in tapes.items()},
    )
    save(folder / "environment.json", info)
    images = info["images"] = verify_images(folder, tapes, True)
    save(folder / "environment.json", info)
    print(json.dumps(images), flush=True)
    if only_images:
        return
    with (folder / "energy.csv").open("wb") as f:
        proc = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            stop = time.monotonic() + 10
            while proc.poll() is None and f.tell() < 250 and time.monotonic() < stop:
                time.sleep(0.1)
            for i, (block, arm, phase) in enumerate(schedule(), 1):
                assert proc.poll() is None and f.tell() >= 250
                name = f"{arm}-{block}"
                result = subprocess.run(
                    [TEST, arm, str(phase)],
                    input=encode(tapes[arm]),
                    timeout=60,
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                )
                if result.stdout:
                    raw, body = result.stdout.split(b"\n", 1)
                    m = json.loads(raw)
                    log = folder / (name + ".csv.gz")
                    log.write_bytes(gzip.compress(body, mtime=0))
                    m.update(
                        trial=name, index=i, block=block, sha256=sha(log), status=result.returncode
                    )
                    save(folder / (name + ".json"), m)
                    assert (m["arm"], m["phase"]) == (arm, phase) and 0 <= m["thermal"] < 2
                    assert m["count"] == len(tapes[arm][1]) and m["last"] == images[arm]["last"]
                    print(i, name, phase, m["count"], "thermal", m["thermal"], flush=True)
                result.check_returncode()
                assert result.stdout and proc.poll() is None
            time.sleep(0.4)
        finally:
            proc.terminate()
            info.update(meter_status=proc.wait(timeout=5), meter_sha256=sha(folder / "energy.csv"))
            save(folder / "environment.json", info)
        assert info["meter_status"] == 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--images-only", action="store_true")
    a = p.parse_args()
    run(a.folder.resolve(), a.images_only)
