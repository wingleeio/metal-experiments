"""Exhaustive integer-microsecond phasing of the two original 120 Hz input scripts."""

import argparse
import csv
import gzip
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.entry.motion import generate, leg_data, script, table, HERE, ONE

RESULT = HERE / "confirmed"
CASES = {"old": "base", "new": "carry"}


def compile_all(folder):
    exe = folder / "sweep"
    flags = ["cc", "-O3", "-std=c11", "-Wall", "-Wextra", "-Werror"]
    objects = []
    for name, mode in CASES.items():
        src = folder / name
        generate(src, mode)
        obj = folder / (name + ".o")
        adapter = "original_run" if name == "old" else "revised_run"
        subprocess.run(
            [*flags, f"-DPLAY={adapter}", f"-I{src}", "-c", HERE / "play.c", "-o", obj], check=True
        )
        objects.append(obj)
    subprocess.run([*flags, HERE / "sweep.c", *objects, "-o", exe], check=True)
    return exe


def launch(exe, scene):
    events = script(scene)
    starts, ends, broad = (list(leg_data(scene, us)) for us in (10**9, 250000, 400000))
    spec = [(a, b, e[0], w[0], q, s) for (a, b, _, q, _, s), e, w in zip(starts, ends, broad)]
    inputs = (
        str(len(events)) + "\n" + "".join(" ".join(map(str, line)) + "\n" for line in events + spec)
    )
    return subprocess.check_output([exe], input=inputs.encode())


def audit(data, scene):
    rows = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(io.StringIO(data.decode()))]
    index = {(r["phase"], r["leg"]): r for r in rows}
    assert len(index) == len(rows) == 8334 * 4
    for i, r in enumerate(rows):
        assert (r["phase"], r["leg"]) == (i // 4, i % 4 + 1)
    # Check both compiled owners against the independent text replay and Python measurements.
    with (RESULT / "phases.csv").open() as f:
        reference = [r for r in csv.DictReader(f) if r["scene"] == scene]
    assert len(reference) == 256
    for r in reference:
        trial = index[int(r["phase"]), int(r["leg"])]
        key = "old" if r["mode"] == "base" else "new"
        assert CASES[key] == r["mode"] and int(r["start"]) == trial["start"]
        n = trial[key + "_stop"] - trial["start"] + 1
        assert n == int(r["ticks"])
        for a, b, unit in (
            ("stop", "stop", 1),
            ("peak", "max_change", ONE),
            ("held", "held", 1),
            ("frac", "fraction", 1),
            ("lag", "lag", ONE),
            ("errors", "mean_lag", n * ONE),
            ("variation", "total_change", ONE),
            ("square", "squared", ONE**2),
        ):
            assert abs(float(r[b]) - trial[key + "_" + a] / unit) < 0.000001, (a, scene, key, trial, r)
        if key == "new":
            assert all(int(r[k]) == trial[k] for k in ("changed", "diff250", "diff400"))
    return rows


def collect(scene, rows):
    training = {0}
    with (RESULT / "phases.csv").open() as f:
        training.update(int(r["phase"]) for r in csv.DictReader(f))
    assert len(training) == 33
    for label, runs in (("all", rows), ("unseen", [r for r in rows if r["phase"] not in training])):
        for leg in range(5):
            group = [r for r in runs if not leg or r["leg"] == leg]
            summary = dict(
                scene=scene,
                subset=label,
                leg=leg,
                legs=len(group),
                any_change=sum(bool(r["changed"]) for r in group),
                last250=sum(bool(r["diff250"]) for r in group),
                last400=sum(bool(r["diff400"]) for r in group),
            )
            for name in ("stop", "peak", "held", "frac", "lag", "errors", "variation", "square"):
                v = [[r[p + "_" + name] for r in group] for p in CASES]
                summary[name + "_better"] = sum(x > y for x, y in zip(*v))
                summary[name + "_worse"] = sum(x < y for x, y in zip(*v))
                if name == "stop":
                    continue
                divisor = dict(peak=ONE, lag=ONE, errors=ONE, variation=ONE, square=ONE**2).get(name, 1)
                for k, x in zip(CASES, v):
                    if name in ("peak", "lag"):
                        summary[k + "_" + name] = max(x) / divisor
                    elif name == "errors":
                        summary[k + "_mean_lag"] = (
                            sum(x) / divisor / sum(r[k + "_stop"] + 1 - r["start"] for r in group)
                        )
                    else:
                        summary[k + "_" + name] = sum(x) / divisor
            if leg == 0:
                print(
                    scene,
                    label,
                    "legs",
                    len(group),
                    "later",
                    summary["stop_worse"],
                    "larger peak",
                    summary["peak_worse"],
                    "extra holds",
                    summary["held_worse"],
                    "fractional",
                    summary["old_frac"],
                    summary["new_frac"],
                    flush=True,
                )
            yield summary


def run(write):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    result = []
    with TemporaryDirectory() as tmp:
        exe = compile_all(Path(tmp))
        for name in ("continuous", "mixed"):
            data = launch(exe, name)
            rows = audit(data, name)
            result.extend(collect(name, rows))
            out = RESULT / (name + ".csv.gz")
            if write:
                out.write_bytes(gzip.compress(data, mtime=0))
            else:
                assert gzip.decompress(out.read_bytes()) == data
    table(RESULT / "sweep.csv", result, write)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    run(p.parse_args().write)
