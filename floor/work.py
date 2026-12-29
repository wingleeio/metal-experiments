#!/usr/bin/env python3
"""Balance offscreen renderer tests across order, position and previous treatment."""

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
from score import sha, power
from analyze import write_table

KEYS = "LKSRCE"
NAMES = dict(zip(KEYS + "I", ["linear", "compact", "opaque", "cached", "compute", "empty", "idle"]))
# Alternating positions, 12 adjacent matched pairs with idle brackets.
PAIRED = "I" + "LSISLI" * 6
MATERIALS = "I" + "SBIBSI" * 6
NAMES["B"] = "batches"
LOOKUP = "I" + "STITSI" * 6
NAMES["T"] = "lookup"
NAMES.update(M="map", P="pair")
DIRECT = "I" + "LMIMLI" * 6
# A balanced four-treatment crossover. Each path runs twice in each position,
# and each ordered pair of neighbors occurs twice inside active blocks.
FLAT = "I" + "".join(
    "".join("STMP"[(k + i) % 4] for k in [0, 1, 3, 2]) + "I" for i in [0, 1, 2, 3, 3, 2, 1, 0]
)
ORDER = [0, 1, 5, 2, 4, 3]
SCHEDULE = "I" + "".join(
    "".join(KEYS[(k + i) % len(KEYS)] for k in ORDER) + "I" for i in range(len(KEYS))
)


def states(samples, start, end):
    selected = [s for s in samples if start <= s["start"] < s["end"] <= end]
    ks = ["gpu_off_ticks", "gpu_p1_ticks", "gpu_other_ticks"]
    if not selected or any(not math.isfinite(s.get(k, math.nan)) for s in selected for k in ks):
        return {}
    ticks = [sum(s[k] for s in selected) for k in ks]
    if min(ticks) < 0 or sum(ticks) <= 0:
        return {}
    return {k[:-5] + "pct": 100 * v / sum(ticks) for k, v in zip(ks, ticks)}


def meter(folder):
    with (folder / "energy.csv").open() as stream:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(stream)]


def run(folder, scene, load, schedule=SCHEDULE):
    folder.mkdir(parents=True, exist_ok=False)
    exe = ROOT / "build/work"
    sampler = ROOT / "build/energy"
    files = [
        *sorted((ROOT / "src").glob("*")),
        ROOT / "floor/work.m",
        ROOT / "floor/build.sh",
        ROOT / "lab/energy.m",
        ROOT / "build.sh",
    ]
    meta = dict(
        scene=scene,
        load=load,
        schedule=schedule,
        executable=sha(exe),
        meter=sha(sampler),
        shaders=sha(ROOT / "build/scroll.metallib"),
        sources={str(p.relative_to(ROOT)): sha(p) for p in files},
        chip=sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
    )
    if (ROOT / "REVISION").is_file():
        meta["portable"] = dict(
            revisions=(ROOT / "REVISION").read_text().splitlines(),
            os=sp.check_output(["sw_vers", "-buildVersion"], text=True).strip(),
            library=sha(ROOT / "build/libscroll.a"),
            header=sha(ROOT / "build/scroll.h"),
            linker=sha(ROOT / "link.sh"),
        )
    with (folder / "blocks.csv").open("x") as results, (folder / "energy.csv").open("x") as output:
        p = sp.Popen([sampler, "--residency"], stdout=output)
        try:
            trial = sp.run([exe, scene, load, schedule], stdout=results, timeout=220)
        finally:
            p.terminate()
            status = p.wait(timeout=8)
    meta.update(
        exit_status=trial.returncode,
        meter_status=status,
        energy=sha(folder / "energy.csv"),
        blocks=sha(folder / "blocks.csv"),
    )
    (folder / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
    trial.check_returncode()
    if status:
        raise RuntimeError("Meter failed")


def summarize(folder):
    meta = json.loads((folder / "manifest.json").read_text())
    schedule = meta["schedule"]
    assert (
        schedule in (SCHEDULE, PAIRED, MATERIALS, LOOKUP, FLAT, DIRECT)
        and not meta["exit_status"]
        and not meta["meter_status"]
    )
    assert meta["scene"] in ("list", "cards") and meta["load"] in ("fixed", "saturated")
    for label in ("energy", "blocks"):
        assert sha(folder / (label + ".csv")) == meta[label]
    energy = meter(folder)
    with (folder / "blocks.csv").open() as stream:
        raw = list(csv.DictReader(stream))
    assert "".join(r["path"] for r in raw) == schedule
    span = 7 if schedule == SCHEDULE else 5 if schedule == FLAT else 3
    rows = []
    for i, r in enumerate(raw):
        start, end = float(r["start"]), float(r["end"])
        seconds = end - start
        key = r["path"]
        count = int(r["batches"]) * int(r["passes"])
        assert not i or start >= float(raw[i - 1]["end"])
        assert int(r["thermal"]) < 2 and seconds >= 3.199 and int(r["block"]) == i + 1
        assert int(r["passes"]) == 16
        if key == "I":
            assert count == 0 and float(r["gpu_seconds"]) == 0
        else:
            assert count > 0 and 0 < float(r["gpu_seconds"]) <= seconds
            if meta["load"] == "fixed":
                assert count == 12800
        info = power(energy, start, end)
        assert info["gpu_mw"] > 0
        rows.append(
            dict(
                block=i + 1,
                round=i // span + 1,
                path=NAMES[key],
                seconds=seconds,
                draws=count,
                thermal=int(r["thermal"]),
                overruns=int(r["overruns"]),
                gpu_us=1e6 * float(r["gpu_seconds"]) / count if count else None,
                cpu_us=1e6 * float(r["cpu_seconds"]) / count if count else None,
                gross_uj=1000 * seconds * info["gpu_mw"] / count if count else None,
                **info,
                **states(energy, start, end),
            )
        )
    for i, r in enumerate(rows):
        if not r["draws"]:
            continue
        a = i // span * span
        idle = (rows[a]["gpu_mw"] + rows[a + span]["gpu_mw"]) / 2
        r["adjacent_idle_mw"] = idle
        r["above_idle_uj"] = r["gross_uj"] - 1000 * r["seconds"] * idle / r["draws"]
    summary = []
    for name in NAMES.values():
        subset = [r for r in rows if r["path"] == name]
        if not subset:
            continue
        v = dict(
            path=name,
            blocks=len(subset),
            draws=sum(r["draws"] for r in subset),
            overruns=sum(r["overruns"] for r in subset),
        )
        for field in [
            "gpu_us",
            "cpu_us",
            "gross_uj",
            "above_idle_uj",
            "gpu_mw",
            "dram_mw",
            "gpu_off_pct",
            "gpu_other_pct",
        ]:
            data = [r[field] for r in subset if r.get(field) is not None]
            v[field] = median(data) if data else None
        summary.append(v)
    return {"per_block.csv": rows, "summary.csv": summary}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--measure", choices=("fixed", "saturated"))
    kind = p.add_mutually_exclusive_group()
    kind.add_argument(
        "--materials", action="store_true", help="12 adjacent pairs of one versus two draw calls"
    )
    kind.add_argument(
        "--lookup", action="store_true", help="12 adjacent pairs of opaque render and compute"
    )
    kind.add_argument("--paired", action="store_true", help="12 adjacent linear and opaque pairs")
    kind.add_argument(
        "--flat", action="store_true", help="Eight rounds of opaque, lookup and two flat group maps"
    )
    kind.add_argument(
        "--direct", action="store_true", help="12 adjacent pairs of original linear and map"
    )
    p.add_argument("--scene", choices=("list", "cards"), default="list")
    a = p.parse_args()
    if (a.flat or a.direct) and a.measure == "saturated":
        p.error("The map comparisons require fixed work.")
    if a.measure:
        run(
            a.folder,
            a.scene,
            a.measure,
            DIRECT
            if a.direct
            else FLAT
            if a.flat
            else LOOKUP
            if a.lookup
            else MATERIALS
            if a.materials
            else PAIRED
            if a.paired
            else SCHEDULE,
        )
    tables = summarize(a.folder)
    for key, rows in tables.items():
        write_table(a.folder / key, rows)
    print((a.folder / "summary.csv").read_text())
