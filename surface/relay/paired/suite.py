"""Check the two-slot compositor on this Mac. There are no display callbacks."""

from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from shared import (
    meter,
    trial,
    tables,
    write_table,
    sha,
    digest,
    save,
    encode,
    quality,
    layout,
    simple,
    quantile,
)

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "build/paired"
TEST = BIN / "test"
ARMS = "SBHJ"
PHASES = (0, 4, 2, 6, 1, 5, 3, 7)
FILES = [
    "KIT.sha256",
    "build/paired/bench.m",
    "build/paired/test",
    "build/paired/energy",
    "build/paired/scroll.metallib",
]


def schedule():
    for b, (phase, first) in enumerate(zip(PHASES, (0, 1, 2, 3, 3, 2, 1, 0)), 1):
        for i in (0, 1, 3, 2):
            yield b, ARMS[(first + i) % 4], phase


def environment():
    return dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
    )


def inputs():
    data = {}
    for k in ARMS:
        raw = (ROOT / f"input-{k}.txt").read_bytes()
        top, *lines = raw.decode().splitlines()
        n, duration = top.split()
        rows = []
        for line in lines:
            due, q, tick, idx, event, target, flags, blocked, action = line.split()
            rows.append(
                (int(tick), int(q), tuple(map(int, (idx, event, target, flags, blocked))), int(action))
            )
        assert len(rows) == int(n) == 1215
        data[k] = (float(duration), rows)
        assert encode(data[k]) == raw
    assert all(simple(data[k]) == simple(data["B"]) for k in ARMS)
    assert all([r[2] for r in data[k][1]] == [r[2] for r in data["B"][1]] for k in ARMS)
    assert data["B"] == data["S"]
    return data


def verify_images(folder, tapes, collect=False):
    def command(k, mode, scale, tape, path):
        result = subprocess.run(
            [TEST, k, mode, "cards", str(scale)],
            input=encode(tape),
            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=220,
        )
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            result.check_returncode()
        path.write_bytes(result.stdout)
        logs = [s for s in result.stderr.decode().splitlines() if s.startswith("width ")]
        assert len(logs) == int(k != "S")
        if logs and mode == "audit":
            path.with_suffix(".layout").write_text(logs[0] + "\n")

    data = {}
    result = {}
    for k in ARMS:
        tape = tapes[k]
        path = folder / (k + ".images.csv")
        if collect:
            command(k, "audit", 2, tape, path)
        with path.open() as f:
            data[k] = list(csv.DictReader(f))
        positions = simple(tape)[1]
        m = quality(data[k], data["S"], positions, 1531, 961)
        assert m["max_error"] <= 1
        if k != "S":
            m.update(layout(path.with_suffix(".layout").read_text().strip(), 1531, 0))
            paired = quality(data[k], data["B"], positions, 1531, 961)
            m.update(vs_cache=paired["hash_differences"], cache_spread=paired["max_pair_px"])
            assert m["columns"] == 1531 and not m["regions"]
            assert not paired["stuck"] and not paired["reverse"]
        m["sha256"] = sha(path)
        result[k] = m
        if collect:
            print(
                k,
                m["count"],
                "max channel",
                m["max_error"],
                "position",
                round(m["peak_px"], 6),
                flush=True,
            )
    return result


def mutations(folder, block, k, tape):
    with gzip.open(folder / f"{k}-{block}.csv.gz", "rt") as f:
        records = list(csv.DictReader(f))
    assert len(records) == len(tape[1])
    actions = []
    count = 0
    for line, (_, _, pkt, action) in zip(records, tape[1]):
        assert not pkt[-1] and int(line["accepted"]) == pkt[0] and int(line["action"]) == action
        if action:
            actions.append(1e6 * (float(line["layer"]) - float(line["producer"])))
            count += action == 2
    assert bool(count) == (k in "HJ")
    return dict(updates=len(actions), curves=count, layer_update_p99_us=quantile(actions, 0.99))


def verify(folder, write=False, images_only=False):
    if not __debug__:
        raise RuntimeError("Use Python assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    assert set(meta["source"]) == set(FILES)
    assert all(len(bytes.fromhex(v)) == 32 for v in meta["source"].values())
    assert meta["source"]["KIT.sha256"] == sha(ROOT / "KIT.sha256")
    assert meta["source"]["build/paired/scroll.metallib"] == sha(ROOT / "build/tile/scroll.metallib")
    assert meta["order"] == [list(s) for s in schedule()]
    tapes = inputs()
    assert meta["positions"] == {k: digest(encode(t)) for k, t in tapes.items()}
    images = verify_images(folder, tapes)
    assert meta["images"] == images
    if images_only:
        return
    assert meta["meter_status"] == 0 and meta["meter_sha256"] == sha(folder / "energy.csv")
    positions = {k: simple(t) for k, t in tapes.items()}
    raw = meter(folder)
    rows = []
    end = 0
    for i, (block, k, phase) in enumerate(schedule(), 1):
        r, end = trial(folder, i, block, k, phase, positions, raw, images, end, phases=len(PHASES))
        r.update(mutations(folder, block, k, tapes[k]))
        rows.append(r)
    out = tables(rows, sys.modules[__name__])
    with TemporaryDirectory() as d:
        for name, values in out.items():
            path = Path(d) / name
            write_table(path, values)
            if write:
                (folder / name).write_bytes(path.read_bytes())
            else:
                assert (folder / name).read_bytes() == path.read_bytes(), name
    print("Complete replays", len(rows), "positions", sum(r["frames"] for r in rows))
    print("Medians                     CPU ms    GPU ms    end MiB   GPU mW    process mJ")
    names = dict(S="Subpixel redraw", B="Manual cache", H="First handoff", J="Earlier handoff")
    for r in out["summary.csv"]:
        print(
            f"{names[r['arm']]:27s} {r['cpu_ms']:6.1f} {r['gpu_ms']:9.1f} {r['end_mib']:10.2f} "
            f"{r['gpu_mw']:8.0f} {r['process_mj']:11.1f}"
        )
    print("GPU mW includes other GPU users. No display or live gesture was measured.")
    print("Lower paired measurements out of eight vs the same subpixel redraw")
    for r in out["changes.csv"]:
        if r["reference"] == "S" and r["metric"] in (
            "cpu_ms",
            "gpu_ms",
            "gpu_mw",
            "process_mj",
            "end_mib",
        ):
            print(
                f"{names[r['target']]:18s} {r['metric']:12s} {r['paired_pct']:+5.1f}%  {r['lower']}/8"
            )


def main(execute):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--time", action="store_true", help="Add 32 replay processes and power measurements."
    )
    group.add_argument("--verify", type=Path, help="Recompute an earlier timed report offline.")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.verify:
        if args.out:
            parser.error("Choose --verify or --out.")
        verify(args.verify.resolve())
        return
    from datetime import datetime

    dest = args.out or ROOT / datetime.now().strftime("run-%Y%m%d-%H%M%S-%f")
    folder = dest.resolve()
    print("Using offscreen Metal textures only.", environment(), flush=True)
    print("Results in", folder, flush=True)
    execute(folder, not args.time)
    verify(folder, write=True, images_only=not args.time)
    print("Passed 4,860 full frames.")
