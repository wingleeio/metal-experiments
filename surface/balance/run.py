"""Bracket S J J S or J S S J on the same offscreen card timeline."""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import csv
import gzip
from pathlib import Path
import json
import os
import platform
import subprocess
from random import Random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.relay.paired import package
from surface.relay.packets import ROOT, encode
from surface.switch.run import client, FIELDS, HEADER, GAP, QUIET
from surface.tile.search import save, sha, digest

HERE = Path(__file__).resolve().parent
REF = ROOT / "surface/relay/paired/m5"
OUT = ROOT / "build/balance"
PIECES, ROUNDS = 64, 16
CLIENTS = "SsJj"
FILES = [
    *package.SOURCES,
    "surface/relay/paired/m5/environment.json",
    "surface/relay/paired/m5/KIT.sha256",
    "surface/relay/paired/m5/S.images.csv",
    "surface/relay/paired/m5/J.images.csv",
    "surface/relay/paired/package.py",
    "surface/relay/replay.c",
    "surface/relay/packets.py",
    "surface/relay/paired/replay.patch",
    "lab/fixtures/continuous.csv",
    "surface/switch/client.m",
    "surface/switch/meter.patch",
    "surface/switch/run.py",
    *("surface/balance/" + k for k in ("run.py", "PLAN.md", "build.sh", "client.patch")),
    *(
        "build/balance/" + k
        for k in (
            "bench.m",
            "meter.m",
            "client.m",
            "Relay.h",
            "Layer.h",
            "client",
            "meter",
            "scroll.metallib",
        )
    ),
]


def order():
    # Each code and its two replicate identities occupy every ordinal
    # equally often per section. Signs are independent across sections.
    rng = Random(35941053)
    plan = []
    for _ in range(PIECES):
        seq = [None] * ROUNDS
        outer = set(rng.sample(range(ROUNDS), ROUNDS // 2))
        for starts in [True, False]:
            rows = [i for i in range(ROUNDS) if (i in outer) == starts]
            sides = [(i, j) for i in range(2) for j in range(2)] * 2
            rng.shuffle(sides)
            for i, (a, b) in zip(rows, sides):
                x = "Ss" if a else "sS"
                y = "Jj" if b else "jJ"
                if not starts:
                    x, y = y, x
                seq[i] = x[0] + y + x[1]
        for k in CLIENTS:
            assert sorted(s.index(k) for s in seq) == [0] * 4 + [1] * 4 + [2] * 4 + [3] * 4
        plan.append(seq)
    return [seq[r] for r in range(ROUNDS) for seq in plan]


def expected(k, ref):
    page = REF / f"{k}.images.csv"
    assert sha(page) == ref["images"][k]["sha256"]
    with page.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1215
    return "".join(f"{r['i']},{r['q16']},{r['sha256']}\n" for r in rows).encode("ascii") * 2


def prepare(folder):
    ref = json.loads((REF / "environment.json").read_text())
    assert sha(OUT / "bench.m") == ref["source"]["build/paired/bench.m"]
    assert sha(OUT / "scroll.metallib") == ref["source"]["build/paired/scroll.metallib"]
    tapes = package.inputs()
    for k in "SJ":
        path = folder / f"input-{k}.txt"
        path.write_bytes(encode(tapes[k]))
        assert sha(path) == ref["positions"][k]
        raw = subprocess.check_output(
            [OUT / "client", k, path, "audit"],
            cwd=ROOT,
            timeout=220,
            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
        )
        assert raw == expected(k, ref), k
        (folder / f"audit-{k}.csv.gz").write_bytes(gzip.compress(raw, mtime=0))
        print(k, "both image passes verified", flush=True)
    return ref


def collect(folder, probe=False):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable assertions. Disable validation for timing.")
    folder.mkdir(parents=True, exist_ok=False)
    ref = prepare(folder)
    config = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        source={k: sha(ROOT / k) for k in FILES},
        clients={},
        order=order()[: PIECES * (1 if probe else ROUNDS)],
        probe=probe,
        gap=GAP,
        quiet=QUIET,
    )
    save(folder / "environment.json", config)
    ledger = []
    frames = bytearray(("client,seq," + FIELDS + ",action,accepted\n").encode())
    with ExitStack() as stack:
        children = {}
        for k in CLIENTS:
            arm = k.upper()
            host = children[k] = stack.enter_context(
                client([OUT / "client", arm, folder / f"input-{arm}.txt"])
            )
            x = config["clients"][k] = host.obj()
            assert (x["arm"], x["count"], x["regions"]) == (arm, 1215, 0)
        meter = stack.enter_context(client([OUT / "meter", "--residency"]))
        head = meter.line()
        assert head.decode().strip() == HEADER
        energy = bytearray(head)
        time.sleep(0.5)
        for seq, arrangement in enumerate(config["order"]):
            for k in arrangement:
                host = children[k]
                time.sleep(GAP)
                meter.send(b"M")
                energy += meter.line()
                host.send(b"R")
                assert host.line() == b"done\n"
                time.sleep(QUIET)
                meter.send(b"M")
                energy += meter.line()
                host.send(b"T")
                item = host.obj()
                assert item["thermal"] < 2 and item["seq"] == seq
                for i in range(item["lo"], item["hi"]):
                    line = host.line()
                    assert int(line.split(b",", 1)[0]) == i
                    frames += f"{k},{seq},".encode("ascii") + line
                if (seq + 1) % PIECES == 0:
                    item["last"] = host.line().decode().strip()
                    assert item["last"] == ref["images"][k.upper()]["last"]
                ledger.append(dict(client=k, **item))
            if (seq + 1) % 16 == 0:
                print(seq + 1, "/", len(config["order"]), "quartets", flush=True)
        assert all(not h.saved for h in [meter, *children.values()])
    (folder / "energy.csv").write_bytes(energy)
    (folder / "slices.json.gz").write_bytes(
        gzip.compress(json.dumps(ledger, sort_keys=True).encode(), mtime=0)
    )
    (folder / "frames.csv.gz").write_bytes(gzip.compress(bytes(frames), mtime=0))
    config["sha256"] = {
        k: sha(folder / k)
        for k in ("energy.csv", "slices.json.gz", "frames.csv.gz", "audit-S.csv.gz", "audit-J.csv.gz")
    }
    save(folder / "environment.json", config)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument(
        "--probe", action="store_true", help="One protocol round only, excluded from analysis."
    )
    a = p.parse_args()
    collect(a.folder.resolve(), a.probe)
