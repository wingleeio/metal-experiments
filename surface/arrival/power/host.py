"""Bracket full delivery on the GPU using four independent offscreen clients."""

from __future__ import annotations
import argparse, csv, gzip, io, json, os, platform, subprocess, time
from contextlib import ExitStack
from pathlib import Path
from protocol import (
    ROOT,
    OUT,
    FILES,
    CLIENTS,
    PIECES,
    ROUNDS,
    FIELDS,
    HEADER,
    QUIET,
    GAP,
    order,
    client,
)
from shared import sha, save


def prepare(folder):
    reference = {"images": {}}
    for arm in "SR":
        tape = ROOT / f"input-{arm}.txt"
        (folder / tape.name).write_bytes(tape.read_bytes())
        env = {**os.environ, "MTL_DEBUG_LAYER": "1"}
        # The timed executable has different driver code from the uninterrupted
        # one. Render every position in both executables on this GPU.
        original = subprocess.check_output(
            [OUT / "test", arm, "audit"], cwd=ROOT, input=tape.read_bytes(), env=env, timeout=240
        )
        rows = list(csv.DictReader(io.StringIO(original.decode())))
        assert len(rows) == 1215
        assert all(int(r["max_error"]) <= int(bool(int(r["q16"]) & 65535)) for r in rows)
        assert (
            max(
                abs(int(r["numerator"]) / int(r["denominator"]) - (int(r["q16"]) & 65535) / 65536)
                for r in rows
            )
            <= 0.004
        )
        expected = "".join(f"{r['i']},{r['q16']},{r['sha256']}\n" for r in rows).encode() * 2
        check = subprocess.check_output(
            [OUT / "client", arm, tape, "audit"], cwd=ROOT, env=env, timeout=450
        )
        assert check == expected, arm
        reference["images"][arm] = {"last": rows[-1]["sha256"]}
        (folder / f"audit-{arm}.csv.gz").write_bytes(gzip.compress(check, mtime=0))
        print(arm, "both image passes verified", flush=True)
    return reference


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
    events = bytearray(b"client,seq,id,due_us,arrive,returned,action,planned_tick\n")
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
                for i in range(item["from"], item["through"]):
                    line = host.line()
                    assert int(line.split(b",", 1)[0]) == i + 1
                    events += f"{k},{seq},".encode("ascii") + line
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
    (folder / "events.csv.gz").write_bytes(gzip.compress(bytes(events), mtime=0))
    config["sha256"] = {
        k: sha(folder / k)
        for k in (
            "energy.csv",
            "slices.json.gz",
            "frames.csv.gz",
            "audit-S.csv.gz",
            "audit-R.csv.gz",
            "events.csv.gz",
        )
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
