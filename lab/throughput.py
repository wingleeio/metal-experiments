#!/usr/bin/env python3
"""Bounded offscreen diagnostic. Never classify these results as display timing."""

from argparse import ArgumentParser
from pathlib import Path
from statistics import median
import csv, json, subprocess as sp
from score import ROOT, sha, power
from analyze import write_table

# Balanced position and preceding-treatment order. Bracket each quartet by idle.
SCHEDULE = "IRPCBI" + "PBRCI" + "BCPRI" + "CRBPI"
# R retained, P packed, B baked, C clear, I idle
# All six orderings of retained, packed and trimmed, bracketed by idle.
CROSSOVER = "I" + "I".join(["RPT", "TPR", "PRT", "TRP", "RTP", "PTR"]) + "I"

# G full glyphs, H trimmed and masked, L trimmed hardware-linear sampling.
FRACTIONAL = CROSSOVER.translate(str.maketrans("RPT", "GHL"))


def run(folder, schedule=SCHEDULE):
    folder.mkdir(exist_ok=False, parents=True)
    meter = ROOT / "build/energy"
    exe = ROOT / "build/throughput"
    meta = dict(
        schedule=schedule,
        seconds=2.8,
        passes=16,
        sources={
            str(p.relative_to(ROOT)): sha(p)
            for p in [
                ROOT / "lab/throughput.m",
                ROOT / "lab/energy.m",
                *sorted((ROOT / "src").glob("*")),
            ]
            if p.is_file()
        },
        shader_sha256=sha(ROOT / "build/scroll.metallib"),
        exe_sha256=sha(exe),
        meter_sha256=sha(meter),
        chip=sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
    )
    with (folder / "energy.csv").open("x") as readings, (folder / "blocks.csv").open("x") as rows:
        p = sp.Popen([meter], stdout=readings)
        try:
            test = sp.run(
                [exe, str(meta["seconds"]), str(meta["passes"]), schedule], stdout=rows, timeout=120
            )
        finally:
            p.terminate()
            if p.wait(timeout=10):
                raise RuntimeError("Energy measurement unavailable")
    meta.update(
        exit_status=test.returncode,
        energy_sha256=sha(folder / "energy.csv"),
        blocks_sha256=sha(folder / "blocks.csv"),
    )
    (folder / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
    test.check_returncode()


def process(folder, write=True):
    m = json.loads((folder / "manifest.json").read_text())
    assert not m["exit_status"] and m["schedule"] in (SCHEDULE, CROSSOVER, FRACTIONAL)
    for f in ("energy", "blocks"):
        assert sha(folder / (f + ".csv")) == m[f + "_sha256"]
    with (folder / "energy.csv").open() as f:
        energy = [{k: float(v) for k, v in s.items()} for s in csv.DictReader(f)]
    with (folder / "blocks.csv").open() as f:
        records = list(csv.DictReader(f))
    assert "".join(r["path"] for r in records) == m["schedule"]
    for i, r in enumerate(records):
        start = float(r["start"])
        end = float(r["end"])
        assert (
            int(r["block"]) == i + 1
            and int(r["passes"]) == m["passes"]
            and end - start >= m["seconds"] - 0.001
        )
        assert not i or start >= float(records[i - 1]["end"])
        r.update(power(energy, start, end))
        assert r["gpu_mw"] > 0
        r["duration"] = end - start
    for i, r in enumerate(records):
        n = int(r["batches"]) * int(r["passes"])
        if r["path"] == "I":
            assert n == 0
            continue
        span = 5 if m["schedule"] == SCHEDULE else 4
        lo = i // span * span
        assert records[lo]["path"] == records[lo + span]["path"] == "I"
        r["gross_uj_draw"] = r["gpu_mw"] * r["duration"] * 1000 / n
        r["baseline_mw"] = (records[lo]["gpu_mw"] + records[lo + span]["gpu_mw"]) / 2
        r["net_uj_draw"] = (r["gpu_mw"] - r["baseline_mw"]) * r["duration"] * 1000 / n
        r["gpu_us_draw"] = 1e6 * float(r["gpu_seconds"]) / n
        r["draws_per_s"] = n / r["duration"]
    if write:
        write_table(folder / "per_draw.csv", records)
    return records


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--measure", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--fractional",
        action="store_true",
        help="Compare three fractional-pixel paths in all six orders.",
    )
    mode.add_argument(
        "--trim", action="store_true", help="Compare trimmed, packed and retained in six orders."
    )
    args = parser.parse_args()
    if args.measure:
        run(args.folder, FRACTIONAL if args.fractional else CROSSOVER if args.trim else SCHEDULE)
    records = process(args.folder)
    for name in "IRPBCTGHL":
        cells = [x for x in records if x["path"] == name]
        if not cells:
            continue
        print(
            name,
            {
                k: round(median(x[k] for x in cells), 3)
                for k in ("gpu_us_draw", "gross_uj_draw", "net_uj_draw", "gpu_mw")
                if k in cells[0]
            },
        )
