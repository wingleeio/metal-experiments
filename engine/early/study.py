"""Package the early-mirror variant or audit its saved Metal measurements."""

from pathlib import Path
import argparse
from collections import Counter
import shutil
import subprocess
import sys
from statistics import median
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
WAKE = HERE.parent / "wake"
sys.path.insert(0, str(WAKE))
from run import INPUT
from report import load, summary

KEYS = ("AH", "PB", "AM", "PT", "PH", "AB", "PM", "AT")


def order():
    for block in range(16):
        for offset in (0, 1, 7, 2, 6, 3, 5, 4):
            yield block + 1, KEYS[(block + offset) % 8]


def build(dest):
    dest.mkdir(parents=True, exist_ok=False)
    for name in INPUT:
        patch = HERE / (name + ".patch")
        if name in ("run.py", "resume.m"):
            subprocess.run(
                ["patch", "-s", "-o", dest / name, WAKE / name], input=patch.read_bytes(), check=True
            )
        else:
            shutil.copyfile(WAKE / name, dest / name)


def score(folder, ref, archive=False):
    with TemporaryDirectory() as d:
        out = Path(d) / "source"
        build(out)
        meta, quality, rows = load(folder, ref, archive, sources=out, sequence=order())
    if not rows:
        return meta, quality, rows, {}
    groups = summary(rows, KEYS)
    for key, values in groups.items():
        current = [r for r in rows if r["arm"] == key]
        baseline = [r for r in rows if r["arm"] == key[0] + "B"]
        assert [t["block"] for t in baseline] == [t["block"] for t in current]
        delta = [r["peak_mib"] - b["peak_mib"] for r, b in zip(current, baseline)]
        values["peak_lower"] = sum(x < 0 for x in delta)
        values["peak_delta"] = median(delta)
        values["peak_pass"] = key[1] in "MT" and values["peak_lower"] == 16
        for unit in ("ms", "cpu_ms", "mj"):
            m = "mirror_" + unit
            values[m] = median(t[m] for t in current)
            values["total_" + unit] = median(t[m] + t["setup_" + unit] for t in current)
        values["cycle_cpu_ms"] = median(
            t["setup_cpu_ms"] + t["mirror_cpu_ms"] + t["cpu_ms"] + t["release_cpu_ms"] for t in current
        )
        values["cycle_mj"] = median(t["setup_mj"] + t["mirror_mj"] + t["energy_mj"] for t in current)
    return meta, quality, rows, groups


def show(folder, ref, archive=False):
    meta, quality, rows, groups = score(folder, ref, archive)
    print(meta["device"], len(rows), "launches, thermal", dict(Counter(r["thermal"] for r in rows)))
    for key, info in quality.items():
        print(key, "max offset error", info["cpu_error"], "max CPU vs GPU", info["cpu_gpu_delta"])
    fields = (
        "warm_mib",
        "idle_mib",
        "peak_mib",
        "peak_lower",
        "peak_delta",
        "first_ms_med",
        "first_ms_max",
        "rest_max_ms_max",
        "misses",
        "no_draw",
        "cycle_cpu_ms",
        "cycle_mj",
        "passes",
        "peak_pass",
    )
    print("arm", *fields)
    for key, row in groups.items():
        print(key, *[round(row[k], 3) if type(row[k]) == float else row[k] for k in fields])


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path)
    p.add_argument("--build", type=Path)
    p.add_argument("--reference", type=Path)
    a = p.parse_args()
    if a.build:
        assert not a.folder and not a.reference
        build(a.build.resolve())
    elif a.folder:
        if not a.reference:
            p.error("Supply the results of a component audit with --reference.")
        show(a.folder.resolve(), a.reference.resolve())
    else:
        assert not a.reference
        for chip in ("m4", "m5"):
            show(HERE / chip, HERE.parent / chip, True)
