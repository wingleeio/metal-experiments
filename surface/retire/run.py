"""Test two Metal 4 slot reclamation policies over the full recorded stream."""

from __future__ import annotations
import argparse
import csv
import gzip
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.tile import confirm, search
from surface.tile.search import ROOT, BIN, PAGES, digest, save, sha
from surface.finish.cost import encode

HERE = Path(__file__).resolve().parent
TEST = ROOT / "build/retire/test"
FILES = [
    *confirm.FILES,
    *("surface/retire/" + s for s in ("PLAN.md", "timing.m", "build.sh", "Metal4.m.patch", "run.py")),
    "build/retire/Metal4.m",
    "build/retire/test",
    "build/retire/scroll.metallib",
]
# Latin square with opposite order in the second half.
ORDERS = ("ABDC", "BCAD", "CDBA", "DACB")
CONFIG = {"A": ("F", 0), "B": ("E", 0), "C": ("F", 1), "D": ("E", 1)}


def plan():
    order = ORDERS + ORDERS[::-1]
    for block in range(8):
        for scene in PAGES[:: (-1) ** block]:
            for code in order[block if scene == "list" else 7 - block]:
                yield block + 1, scene, code


def schedules():
    ts = confirm.sequences()
    return {page: ts[page, "C"] for page in PAGES}


def references(scene, tape):
    records = csv.DictReader(io.StringIO(confirm.expected(scene, "C", tape).decode("ascii")))
    return list(records)


def verify_images(folder, tapes, collect=False):
    images = {}
    for scene, tape in tapes.items():
        path = folder / (scene + ".images.csv")
        if collect:
            data = subprocess.check_output(
                [TEST, "--verify", scene, "0"],
                input=encode(tape),
                timeout=180,
                cwd=ROOT,
                env={**os.environ, "MTL_DEBUG_LAYER": "1"},
            )
            path.write_bytes(data)
        with path.open() as f:
            rows = list(csv.DictReader(f))
        ref = references(scene, tape)
        assert len(rows) == len(ref)
        for i, (expected, row) in enumerate(zip(ref, rows)):
            assert all(row[key] == expected[key] for key in ("i", "q16", "bytes", "sha256"))
            assert (int(row["slot"]), int(row["value"])) == (i % 2, i + 1)
        images[scene] = sha(path)
    return images


def verify_endpoints(meta, rows, ref):
    # Slots used only in warmup contain index 14 or 15 of the stream.
    latest = [14, 15]
    for i, row in enumerate(rows):
        latest[int(row["slot"])] = i
    for k, i in enumerate(latest):
        assert meta[f"end{k}"] == [int(ref[i]["q16"]), ref[i]["sha256"]]


def run(folder):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Use assertions and time with validation off.")
    folder.mkdir(exist_ok=False, parents=True)
    tapes = schedules()
    refs = {s: references(s, t) for s, t in tapes.items()}
    info = search.environment()
    info.update(
        source={f: sha(ROOT / f) for f in FILES},
        order=list(plan()),
        config=CONFIG,
        positions={scene: digest(encode(t)) for scene, t in tapes.items()},
    )
    save(folder / "environment.json", info)
    info["images"] = verify_images(folder, tapes, True)
    save(folder / "environment.json", info)
    print("Verified 2,172 event completions and full-size reference images.", flush=True)
    with (folder / "energy.csv").open("wb") as f:
        proc = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            stop = time.monotonic() + 10
            while proc.poll() is None and f.tell() < 250 and time.monotonic() < stop:
                time.sleep(0.1)
            for i, (block, scene, code) in enumerate(plan(), 1):
                assert proc.poll() is None and f.tell() >= 250
                method, counters = CONFIG[code]
                name = f"{scene}-{code}-{block}"
                result = subprocess.run(
                    [TEST, method, scene, str(counters)],
                    input=encode(tapes[scene]),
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
                        trial=name,
                        code=code,
                        index=i,
                        block=block,
                        scene=scene,
                        sha256=sha(log),
                        status=result.returncode,
                    )
                    save(folder / (name + ".json"), m)
                    rows = list(csv.DictReader(io.StringIO(body.decode("ascii"))))
                    assert len(rows) == m["count"] == len(refs[scene])
                    assert (m["method"], m["counters"]) == (method, counters) and 0 <= m["thermal"] < 2
                    verify_endpoints(m, rows, refs[scene])
                    print(i, name, m["count"], "thermal", m["thermal"], flush=True)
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
    run(p.parse_args().folder.resolve())
