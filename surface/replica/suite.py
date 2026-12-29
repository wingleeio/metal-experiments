"""Check the two-slot compositor on this Mac. There are no display callbacks."""

from __future__ import annotations
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory

from shared import meter, trial, tables, write_table, sha, digest, save, encode, quality, layout

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "build/replica"
TEST = BIN / "test"
ARMS = "ASBF"
PHASES = (0, 4, 2, 6, 1, 5, 3, 7)
FILES = [
    "KIT.sha256",
    "build/replica/bench.m",
    "build/replica/test",
    "build/replica/energy",
    "build/replica/scroll.metallib",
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
    def read(arm):
        raw = (ROOT / ("input-" + arm + ".txt")).read_bytes()
        header, *lines = raw.decode("ascii").splitlines()
        count, duration = header.split()
        tape = float(duration), [(float(t), int(q)) for t, q in (s.split() for s in lines)]
        assert len(lines) == int(count) == (830 if arm == "A" else 1091)
        assert encode(tape) == raw
        return tape

    direct = read("A")
    sub = read("S")
    assert direct[0] == sub[0]
    return dict(A=direct, S=sub, B=sub, F=sub)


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
        assert len(logs) == int(k in "BF")
        if logs and mode == "audit":
            path.with_suffix(".layout").write_text(logs[0] + "\n")

    data = {}
    result = {}
    for label in ("A", "S", "B", "F", "integer"):
        arm = "F" if label == "integer" else label
        ref = "A" if label in ("A", "integer") else "S"
        tape = tapes["A" if label == "integer" else arm]
        path = folder / (label + ".images.csv")
        if collect:
            command(arm, "audit", 2, tape, path)
        with path.open() as f:
            data[label] = list(csv.DictReader(f))
        m = quality(data[label], data[ref], tape[1], 1531, 961)
        if arm in "BF":
            m.update(
                layout(path.with_suffix(".layout").read_text().strip(), 1531, 4 if arm == "F" else 0)
            )
            assert (m["columns"], m["regions"]) == ((907, 4) if arm == "F" else (1531, 0))
        if label == "F":
            paired = quality(data[label], data["B"], tape[1], 1531, 961)
            m.update(vs_cache=paired["hash_differences"], cache_spread=paired["max_pair_px"])
        m["sha256"] = sha(path)
        result[label] = m
        if collect:
            print(
                label,
                m["count"],
                "max channel",
                m["max_error"],
                "position",
                round(m["peak_px"], 6),
                flush=True,
            )
    for scale in (1, 2):
        name = "F-cards-" + str(scale)
        path = folder / (name + ".sweep.csv")
        if collect:
            sweep = 15.0, [(i / 240, i << 16) for i in range(3072)]
            command("F", "sweep", scale, sweep, path)
        assert path.read_text() == f"1531,961,{scale},3072,0\n"
        result[name] = sha(path)
        if collect:
            print(name, "3072 exact", flush=True)
    return result


def verify(folder, write=False, images_only=False):
    if not __debug__:
        raise RuntimeError("Use Python assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    assert set(meta["source"]) == set(FILES)
    assert all(len(bytes.fromhex(v)) == 32 for v in meta["source"].values())
    assert meta["source"]["KIT.sha256"] == sha(ROOT / "KIT.sha256")
    assert meta["source"]["build/replica/scroll.metallib"] == sha(ROOT / "build/tile/scroll.metallib")
    assert meta["order"] == [list(s) for s in schedule()]
    tapes = inputs()
    assert meta["positions"] == {k: digest(encode(t)) for k, t in tapes.items()}
    images = verify_images(folder, tapes)
    assert meta["images"] == images
    if images_only:
        return
    assert meta["meter_status"] == 0 and meta["meter_sha256"] == sha(folder / "energy.csv")
    raw = meter(folder)
    rows = []
    end = 0
    for i, (block, k, phase) in enumerate(schedule(), 1):
        r, end = trial(folder, i, block, k, phase, tapes, raw, images, end, phases=len(PHASES))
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
    names = dict(A="Integer redraw", S="Subpixel redraw", B="Full cache", F="Smaller cache")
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
    print("Passed 4,933 full frames and 6,144 integer sweep frames.")
