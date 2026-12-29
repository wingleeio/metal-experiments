"""Independent fit check, each process owns an offscreen Metal 4 renderer."""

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
from surface.finish import cost
from surface.tile import rank, search
from surface.tile.search import BIN, ROOT, HERE, PAGES, SCENES, save, sha, digest

FILES = [
    *search.FILES,
    "surface/tile/rank.py",
    "surface/tile/confirm.py",
    "surface/tile/CONFIRM.md",
    "surface/compact/report.py",
    "surface/finish/cost.py",
    "surface/finish/replay.c",
    "surface/finish/replay.py",
    "surface/finish/experimental.h",
    "src/Glide.h",
]
ORDERS = ("ABC", "CBA", "BCA", "ACB", "CAB", "BAC")


def plan():
    for block in range(6):
        for scene in PAGES[:: (-1) ** block]:
            order = ORDERS[(block + PAGES.index(scene) * 3) % 6]
            for code in order:
                yield block + 1, scene, code


def name(block, scene, arm):
    return f"{scene}-{arm}-{block}"


def sequences():
    data = cost.inputs(("extended", "taper"))
    return {
        (scene, arm): data["whole", scene, "taper" if arm == "C" else "extended"]
        for scene in PAGES
        for arm in "ABC"
    }


def variant(pick, arm):
    return ("M", 0) if arm == "A" else (pick["code"], pick["shape"])


def expected(scene, arm, tape):
    if arm != "C":
        return search.reference(scene)
    ref = search.reference(scene)
    table = {int(r["q16"]): r["sha256"] for r in csv.DictReader(io.StringIO(ref.decode()))}
    with (ROOT / "surface/finish/data" / (scene + ".csv")).open() as stream:
        for r in csv.DictReader(stream):
            assert table.setdefault(int(r["q16"]), r["sha256"]) == r["sha256"]
    nbytes = 4 * search_size(scene)
    lines = [ref.splitlines(keepends=True)[0]]
    for i, (_, q) in enumerate(tape[1]):
        lines.append(f"{i},{q},{nbytes},{table[q]},0,0,0\n".encode("ascii"))
    return b"".join(lines)


def search_size(scene):
    from surface.compact.inputs import SIZES

    w, h = SIZES[scene]
    return w * h


def images(sequences, pick, execute):
    for arm in "ABC":
        _, shape = variant(pick, arm)
        for scene in SCENES if arm != "C" else PAGES:
            tape = sequences[scene, arm] if scene != "edge" else rank.positions(scene)
            want = expected(scene, arm, tape)
            if execute:
                got = subprocess.check_output(
                    [BIN / "main", "--verify", scene, str(shape)],
                    cwd=ROOT,
                    input=cost.encode(tape),
                    timeout=240,
                    env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                )
                assert got == want, (scene, arm, shape, digest(got), digest(want))
                print("Matched", scene, arm, shape, len(tape[1]), flush=True)
            yield dict(scene=scene, arm=arm, shape=shape, steps=len(tape[1]), sha256=digest(want))


def collect(folder, screen):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable Python assertions. Disable Metal validation for timed runs.")
    pick = rank.verify(screen)
    tapes = sequences()
    folder.mkdir(parents=True, exist_ok=False)
    info = search.environment()
    info.update(
        schedule=list(plan()),
        pick=pick,
        positions=cost.checks(tapes),
        source={f: sha(ROOT / f) for f in FILES},
        images=[],
    )
    save(folder / "environment.json", info)
    for item in images(tapes, pick, True):
        info["images"].append(item)
        save(folder / "environment.json", info)
    with (folder / "energy.csv").open("wb") as f:
        meter = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            time.sleep(0.75)
            for index, (block, scene, arm) in enumerate(plan(), 1):
                if meter.poll() is not None or not f.tell():
                    raise RuntimeError("Meter unavailable")
                trial = name(block, scene, arm)
                code, shape = variant(pick, arm)
                result = subprocess.run(
                    [BIN / "main", code, scene, str(shape)],
                    cwd=ROOT,
                    input=cost.encode(tapes[scene, arm]),
                    stdout=subprocess.PIPE,
                    timeout=60,
                )
                if result.stdout:
                    header, body = result.stdout.split(b"\n", 1)
                    m = json.loads(header)
                    path = folder / (trial + ".csv.gz")
                    path.write_bytes(gzip.compress(body, mtime=0))
                    m.update(
                        index=index,
                        block=block,
                        scene=scene,
                        arm=arm,
                        trial=trial,
                        status=result.returncode,
                        shape=shape,
                        sha256=sha(path),
                    )
                    save(folder / (trial + ".json"), m)
                    print(index, trial, m["count"], "thermal", m["thermal"], flush=True)
                    assert m["thermal"] < 2 and m["code"] == code
                result.check_returncode()
                if not result.stdout or meter.poll() is not None:
                    raise RuntimeError("Missing result")
            time.sleep(0.4)
        finally:
            meter.terminate()
            info.update(meter_status=meter.wait(timeout=5), meter_sha256=sha(folder / "energy.csv"))
            save(folder / "environment.json", info)
        assert info["meter_status"] == 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--screen", type=Path, default=HERE / "screen")
    a = p.parse_args()
    collect(a.folder.resolve(), a.screen.resolve())
