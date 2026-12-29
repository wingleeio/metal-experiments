"""Replay the integer and fractional card positions through actual offscreen pipelines."""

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
from surface.tile import confirm, search
from surface.tile.search import save, sha, digest, ROOT
from surface.finish.cost import encode

HERE = Path(__file__).resolve().parent
BASE = ROOT / "surface/baseline/data/cards"
BENCH = ROOT / "build/original/test"
ARM = {"A": ("O", 0), "B": ("D", 6), "C": ("M", 0), "D": ("D", 6)}
ORDER = ("ABDC", "BCAD", "CDBA", "DACB")
FILES = [
    *confirm.FILES,
    "surface/original/PLAN.md",
    "surface/original/main.patch",
    "surface/original/Classic.h",
    "surface/original/build.sh",
    "surface/original/run.py",
    "build/original/main.m",
    "build/original/test",
    "build/original/scroll.metallib",
]


def plan():
    for k, order in enumerate(ORDER + ORDER[::-1], 1):
        for arm in order:
            yield k, arm


def sequences():
    input_hash = sha(BASE / "motion.csv")
    meta = json.loads((BASE / "raw-01.json").read_text())
    new = json.loads((BASE / "extended-01.json").read_text())
    path = BASE / "raw-01.csv.gz"
    assert meta["motion_sha256"] == input_hash == new["motion_sha256"]
    assert meta["inputs"] == new["inputs"] == 1129 and meta["trace_sha256"] == sha(path)
    assert "retained" in meta["args"] and "--metal4" not in meta["args"]
    assert not meta["exit_status"] and not meta["unknown"] and not meta["errors"]
    with gzip.open(path, "rt") as f:
        rows = [r for r in csv.DictReader(f) if int(r["measured"]) and float(r["commit"])]
    assert len(rows) == meta["submitted"] == 830 and all(
        float(r["offset"]) == float(r["visual_offset"]) for r in rows
    )
    q = [(float(r["commit"]) - meta["start"], int(r["offset"]) << 16) for r in rows]
    data = confirm.sequences()
    dur = max(meta["end"] - meta["start"], data["cards", "A"][0])
    return {
        "A": (dur, q),
        "B": (dur, q),
        "C": (dur, data["cards", "A"][1]),
        "D": (dur, data["cards", "C"][1]),
    }


def validation(folder, tapes, collect=False):
    images = {}
    for arm, option, shape in (("B", "--integer", 6), ("C", "--verify", 0), ("D", "--verify", 6)):
        path = folder / (arm + ".images.csv")
        if collect:
            with path.open("wb") as stream:
                subprocess.run(
                    [BENCH, option, "cards", str(shape)],
                    cwd=ROOT,
                    input=encode(tapes[arm]),
                    env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                    check=True,
                    stdout=stream,
                    timeout=180,
                )
        if arm == "B":
            shared = {
                int(r["q16"]): r["sha256"]
                for r in csv.DictReader((BASE / "pixels-m5.csv").read_text().splitlines())
            }
            with path.open() as f:
                rows = list(csv.DictReader(f))
            assert len(rows) == 830
            for i, (r, (_, q)) in enumerate(zip(rows, tapes[arm][1])):
                assert int(r["i"]) == i and int(r["q16"]) == q and int(r["bytes"]) == 1531 * 961 * 4
                assert (
                    len(bytes.fromhex(r["sha256"])) == 32
                    and shared.setdefault(q, r["sha256"]) == r["sha256"]
                )
                assert not int(r["different"]) and not int(r["max_error"])
        else:
            source = "A" if arm == "C" else "C"
            assert path.read_bytes() == confirm.expected("cards", source, tapes[arm])
        images[arm] = sha(path)
    return images


def run(folder):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Use assertions. Validation is an independent step.")
    folder.mkdir(parents=True, exist_ok=False)
    tapes = sequences()
    info = search.environment()
    info.update(
        source={f: sha(ROOT / f) for f in FILES},
        arms=ARM,
        order=list(plan()),
        positions={arm: digest(encode(t)) for arm, t in tapes.items()},
    )
    save(folder / "environment.json", info)
    info["images"] = validation(folder, tapes, True)
    save(folder / "environment.json", info)
    print("Integer and fractional images verified.", flush=True)
    with (folder / "energy.csv").open("wb") as f:
        proc = subprocess.Popen([search.BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            deadline = time.monotonic() + 10
            while proc.poll() is None and f.tell() < 250 and time.monotonic() < deadline:
                time.sleep(0.10)
            for i, (block, arm) in enumerate(plan(), 1):
                assert proc.poll() is None and f.tell() >= 250
                code, shape = ARM[arm]
                name = f"{arm}-{block}"
                result = subprocess.run(
                    [BENCH, code, "cards", str(shape)],
                    cwd=ROOT,
                    input=encode(tapes[arm]),
                    stdout=subprocess.PIPE,
                    timeout=60,
                )
                if result.stdout:
                    raw, body = result.stdout.split(b"\n", 1)
                    m = json.loads(raw)
                    log = folder / (name + ".csv.gz")
                    log.write_bytes(gzip.compress(body, mtime=0))
                    m.update(
                        index=i,
                        block=block,
                        arm=arm,
                        scene="cards",
                        trial=name,
                        sha256=sha(log),
                        shape=shape,
                        status=result.returncode,
                    )
                    save(folder / (name + ".json"), m)
                    assert m["code"] == code and m["thermal"] < 2
                    print(i, name, m["count"], "thermal", m["thermal"], flush=True)
                result.check_returncode()
                if not result.stdout or proc.poll() is not None:
                    raise RuntimeError("Missing result")
            time.sleep(0.4)
        finally:
            proc.terminate()
            info.update(meter_status=proc.wait(timeout=5), meter_sha256=sha(folder / "energy.csv"))
            save(folder / "environment.json", info)
        assert info["meter_status"] == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder.resolve())
