"""Price identical endpoint images with zero or more application updates between keys."""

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
from surface.coast import audit, capture
from surface.coast.capture import HERE, ROOT
from surface.tile.search import BIN, save, sha, digest, environment

REPEATS = {"cards": 1, "list": 3, "wide": 4}
PAGES = tuple(REPEATS)
TEST = ROOT / "build/coast-bench"
DATA = HERE / "data"
FILES = list(
    dict.fromkeys(
        [
            *capture.FILES,
            "src/Usage.h",
            "src/Pack.h",
            "src/Metal4.m",
            "src/Renderer.h",
            "src/Metal4.h",
            "src/Trace.h",
            "lab/energy.m",
            "surface/tile/search.py",
            "surface/coast/COST.md",
            "surface/coast/NOMINAL.md",
            "surface/coast/audit.py",
            "surface/coast/check.py",
            "surface/coast/bench.m",
            "surface/coast/bench.sh",
            "surface/coast/cost.py",
            "surface/coast/data/plans.csv",
            *(f"surface/coast/data/{page}.{suffix}" for page in PAGES for suffix in ("txt", "csv")),
            "build/coast-bench",
            "build/scroll.metallib",
            "build/scroll.h",
            "build/libscroll.a",
            "build/tile/energy",
        ]
    )
)


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def plan():
    for b in range(8):
        shift = b % len(PAGES)
        for page in PAGES[shift:] + PAGES[:shift]:
            for arm in "MK" if (b + PAGES.index(page)) % 2 == 0 else "KM":
                yield b + 1, page, arm


def stream(scene):
    inputs = {int(line.split()[0]): line for line in (DATA / (scene + ".txt")).read_text().splitlines()}
    images = {
        (int(r["case"]), int(r["index"])): r["sha256"]
        for r in rows(DATA / (scene + ".csv"))
        if r["mode"] == "M"
    }
    keys = [
        int(r["case"]) for r in rows(DATA / "plans.csv") if r["scene"] == scene and int(r["eligible"])
    ]
    assert keys and all(keys)
    order = keys * REPEATS[scene]
    lines = []
    expected = []
    for p, i in enumerate(order):
        line = inputs[i]
        lines.append(line + "\n")
        for knot in range(int(line.split()[1])):
            expected.append((len(expected), p, i, knot, images[i, knot * 2]))
    return "".join(lines).encode("ascii"), expected


def images(folder, tapes, execute=False):
    results = {}
    for scene, (inp, expected) in tapes.items():
        manual = None
        earlier = {
            (int(r["case"]), int(r["index"])): int(r["q16"])
            for r in rows(DATA / (scene + ".csv"))
            if r["mode"] == "M"
        }
        for arm in "MK":
            name = scene + "-" + arm + ".images.csv"
            f = folder / name
            if execute:
                out = subprocess.check_output(
                    [TEST, arm, scene, "audit"],
                    cwd=ROOT,
                    input=inp,
                    timeout=180,
                    env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                )
                f.write_bytes(out)
            got = rows(f)
            assert len(got) == len(expected)
            for a, b in zip(got, expected):
                assert tuple(int(a[k]) for k in ("i", "episode", "case", "knot")) == b[:4], (name, a, b)
                assert len(bytes.fromhex(a["sha256"])) == 32
                q = int(a["q16"])
                assert q == earlier[b[2], 2 * b[3]]
                assert 0 <= int(a["max_error"]) <= int(q % 65536 != 0), (name, a)
                assert int(a["denominator"]) > 0
                assert (
                    abs(int(a["numerator"]) / int(a["denominator"]) - (q % 65536) / 65536) <= 0.004
                ), (name, a)
                if not q % 65536:
                    assert a["sha256"] == b[4], (name, a, b)
            if arm == "M":
                manual = got
            else:
                assert got == manual, [(k, v) for k, v in zip(got, manual) if k != v][:2]
            results[name] = sha(f)
    return results


def run(folder, only_images=False):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Use assertions and run the meter without the Metal debug layer")
    folder.mkdir(exist_ok=False, parents=True)
    audit.archive()
    tapes = {s: stream(s) for s in PAGES}
    info = environment()
    info.update(
        source={k: sha(ROOT / k) for k in FILES},
        order=list(plan()),
        inputs={k: digest(v[0]) for k, v in tapes.items()},
    )
    save(folder / "environment.json", info)
    info["images"] = images(folder, tapes, True)
    save(folder / "environment.json", info)
    print("All", sum(len(t[1]) for t in tapes.values()) * 2, "images match", flush=True)
    if only_images:
        return
    with (folder / "energy.csv").open("wb") as f:
        proc = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            stop = time.monotonic() + 10
            while proc.poll() is None and f.tell() < 250 and time.monotonic() < stop:
                time.sleep(0.1)
            for i, (block, scene, code) in enumerate(plan(), 1):
                assert proc.poll() is None and f.tell() >= 250
                name = f"{scene}-{code}-{block}"
                inp, ref = tapes[scene]
                result = subprocess.run(
                    [TEST, code, scene, "time"], input=inp, timeout=60, cwd=ROOT, stdout=subprocess.PIPE
                )
                if result.stdout:
                    raw, body = result.stdout.split(b"\n", 1)
                    m = json.loads(raw)
                    log = folder / (name + ".csv.gz")
                    log.write_bytes(gzip.compress(body, mtime=0))
                    m.update(
                        trial=name,
                        index=i,
                        block=block,
                        scene=scene,
                        sha256=sha(log),
                        status=result.returncode,
                    )
                    save(folder / (name + ".json"), m)
                    assert (
                        m["frames"] == len(ref)
                        and m["episodes"] == ref[-1][1] + 1
                        and m["last"] == ref[-1][-1]
                    )
                    assert m["method"] == code and 0 <= m["thermal"] < 2
                    print(i, name, m["frames"], "thermal", m["thermal"], flush=True)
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
