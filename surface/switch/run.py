"""Interleave small pieces of the original card replay under the same whole-GPU meter."""

from __future__ import annotations
import argparse
from contextlib import ExitStack, contextmanager
import gzip
from itertools import combinations, permutations
import json
import os
from pathlib import Path
import platform
from random import Random
import select
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.center.run import ROOT, encode, sha, inputs
from surface.tile.search import save
from surface.replica import package

HERE = Path(__file__).resolve().parent
OUT = ROOT / "build/switch"
REF = ROOT / "surface/replica/m5"
PIECES = 64
ROUNDS = 8
ARMS = "ISBF"
GAP = 0.020
QUIET = 1.0 / 120
FILES = [
    *package.SOURCES,
    "surface/replica/m5/KIT.sha256",
    "surface/replica/m5/environment.json",
    "surface/switch/PLAN.md",
    "surface/switch/meter.patch",
    "surface/switch/client.m",
    "surface/switch/build.sh",
    "surface/switch/run.py",
    *("build/switch/" + f for f in ("client", "meter", "meter.m", "bench.m", "scroll.metallib")),
]
FIELDS = "i,q16,due,arrive,begin,encoded,producer,layer,composition,returned,app_start,app_end,ca_start,ca_end,waited"
HEADER = "start,end,gpu_mj,alt_gpu_mj,cpu_mj,dram_mj,gpu_off_ticks,gpu_p1_ticks,gpu_other_ticks"


def order():
    # Shuffle the four balanced rows in two independent cycles at each
    # piece. Every arm appears twice at each ordinal *for that piece*.
    rng = Random(208864)
    assignments = []
    for _ in range(PIECES):
        arms = list(ARMS)
        rng.shuffle(arms)
        square = ["".join(arms[(j + k) % 4] for j in (0, 1, 3, 2)) for k in range(4)]
        rows = rng.sample(square, 4) + rng.sample(square, 4)
        for k in ARMS:
            assert sorted(s.index(k) for s in rows) == [0, 0, 1, 1, 2, 2, 3, 3]
        assert all(sum(a + b in r for r in rows) == 2 for a, b in permutations(ARMS, 2))
        assert all(sum(r.index(a) < r.index(b) for r in rows) == 4 for a, b in combinations(ARMS, 2))
        assignments.append(rows)
    return [rows[r] for r in range(ROUNDS) for rows in assignments]


class Lines:
    """Bounded control channel. A missing child response invalidates the interval."""

    def __init__(self, proc):
        self.proc = proc
        self.saved = bytearray()

    def send(self, key):
        self.proc.stdin.write(key)
        self.proc.stdin.flush()

    def line(self):
        while b"\n" not in self.saved:
            f = self.proc.stdout
            if not select.select([f], [], [], 90)[0]:
                raise TimeoutError("The offscreen client did not answer.")
            chunk = os.read(f.fileno(), 65536)
            if not chunk:
                raise RuntimeError(f"Client returned {self.proc.poll()} before its response.")
            self.saved.extend(chunk)
            assert len(self.saved) < 131072
        i = self.saved.index(10) + 1
        value = bytes(self.saved[:i])
        del self.saved[:i]
        return value

    def obj(self):
        return json.loads(self.line())


@contextmanager
def client(args):
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=ROOT) as p:
        try:
            yield Lines(p)
            p.stdin.close()
            assert p.wait(timeout=30) == 0
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()


def collect(folder, probe=False):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Use assertions. Disable the Metal debug layer during measurement.")
    reference = json.loads((REF / "environment.json").read_text())
    folder.mkdir(parents=True, exist_ok=False)
    tape = folder / "input-S.txt"
    tape.write_bytes(encode(inputs()["B"]))
    assert sha(tape) == reference["positions"]["S"]
    assert sha(OUT / "bench.m") == reference["source"]["build/replica/bench.m"]
    assert sha(OUT / "scroll.metallib") == reference["source"]["build/replica/scroll.metallib"]
    meta = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        source={name: sha(ROOT / name) for name in FILES},
        tape=sha(tape),
        clients={},
        order=order()[: PIECES * (1 if probe else ROUNDS)],
        probe=probe,
        quiet=QUIET,
        gap=GAP,
    )
    seconds = float(tape.read_text().splitlines()[0].split()[1]) / PIECES
    save(folder / "environment.json", meta)
    ledger = []
    frames = bytearray(("arm,seq," + FIELDS + "\n").encode())
    with ExitStack() as stack:
        hosts = {}
        for arm in "SBF":
            child = hosts[arm] = stack.enter_context(client([OUT / "client", arm, tape]))
            config = meta["clients"][arm] = child.obj()
            assert (config["arm"], config["count"]) == (arm, 1091)
            assert config["regions"] == (4 if arm == "F" else 0)
        meter = stack.enter_context(client([OUT / "meter", "--residency"]))
        head = meter.line()
        assert head.decode().strip() == HEADER
        energy = bytearray(head)
        time.sleep(0.5)
        for seq, arrangement in enumerate(meta["order"]):
            for arm in arrangement:
                time.sleep(GAP)
                meter.send(b"M")
                energy += meter.line()
                if arm == "I":
                    time.sleep(seconds)
                else:
                    host = hosts[arm]
                    host.send(b"R")
                    assert host.line() == b"done\n"
                time.sleep(QUIET)
                meter.send(b"M")
                energy += meter.line()
                if arm == "I":
                    record = dict(seq=seq)
                else:
                    host.send(b"T")
                    record = host.obj()
                    assert record["thermal"] < 2 and record["seq"] == seq
                    for i in range(record["lo"], record["hi"]):
                        row = host.line()
                        assert int(row.split(b",", 1)[0]) == i
                        frames += f"{arm},{seq},".encode("ascii") + row
                    if (seq + 1) % PIECES == 0:
                        record["last"] = host.line().decode().strip()
                        assert record["last"] == reference["images"][arm]["last"]
                ledger.append(dict(arm=arm, **record))
            if (seq + 1) % 16 == 0:
                print("Completed groups", seq + 1, "of", len(meta["order"]), flush=True)
        assert all(not h.saved for h in [meter, *hosts.values()])
    (folder / "energy.csv").write_bytes(energy)
    (folder / "slices.json.gz").write_bytes(
        gzip.compress(json.dumps(ledger, sort_keys=True).encode(), mtime=0)
    )
    (folder / "frames.csv.gz").write_bytes(gzip.compress(bytes(frames), mtime=0))
    meta["sha256"] = {k: sha(folder / k) for k in ("energy.csv", "slices.json.gz", "frames.csv.gz")}
    save(folder / "environment.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument(
        "--probe", action="store_true", help="Check protocol for one round. Excluded from comparisons."
    )
    a = p.parse_args()
    collect(a.folder.resolve(), a.probe)
