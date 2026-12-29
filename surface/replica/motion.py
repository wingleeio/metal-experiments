"""Project the measured images onto the original M5 Max opportunity traces."""

from __future__ import annotations
import argparse
import csv
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.center import run
from surface.finish.replay import UNIT, displacement, sha, packets, windows, write_table, recover

HERE = Path(__file__).resolve().parent
BASE = run.ROOT / "surface/baseline/data/cards"


def read(folder, arm, stream):
    name = "raw" if arm == "A" else "extended"
    meta = json.loads((BASE / (name + "-01.json")).read_text())
    path = BASE / (name + "-01.csv.gz")
    assert sha(path) == meta["trace_sha256"] and sha(BASE / "motion.csv") == meta["motion_sha256"]
    with gzip.open(path, "rt") as f:
        frames = [
            {k: float(v) for k, v in r.items()}
            for r in csv.DictReader(f)
            if int(r["measured"]) and float(r["commit"])
        ]
    assert len(frames) == meta["submitted"]
    calls = {round(r["commit"] - meta["start"], 9): r for r in frames}
    assert len(calls) == len(frames)
    path = folder / (arm + ".images.csv")
    info = json.loads((folder / "environment.json").read_text())
    assert info["images"][arm]["sha256"] == sha(path)
    with path.open() as f:
        images = list(csv.DictReader(f))
    assert len(images) == len(stream)
    shown = []
    for i, (r, (due, q)) in enumerate(zip(images, stream)):
        assert (int(r["i"]), int(r["q16"])) == (i, q)
        t = calls.pop(round(due, 9))
        if arm == "A" or not int(t["event_flags"]) & 4:
            assert q == recover(t["visual_offset"])
        projection = (q // UNIT) + int(r["numerator"]) / int(r["denominator"])
        assert abs(projection - q / UNIT) <= 0.004
        if t["actual"] > 0:
            assert not shown or shown[-1]["actual"] < t["actual"]
            shown.append(dict(t, q=q, y=projection, sha=r["sha256"]))
    assert len(calls) == (0 if arm == "A" else 2)
    assert all(int(t["event_flags"]) & 5 == 5 for t in calls.values())
    return meta["epoch"], shown


def stops(folder, arm, stream):
    epoch, shown = read(folder, arm, stream)
    for i, (start, end, last, dest) in enumerate(windows(packets(BASE / "motion.csv")), 1):
        ids = [
            j
            for j, r in enumerate(shown)
            if int(r["event_flags"]) & 1 and start <= (r["sampled"] - epoch) * 1.0e6 < end
        ]
        assert ids and ids[0] > 0 and ids == list(range(ids[0], ids[-1] + 1))
        leg = shown[ids[0] - 1 : ids[-1] + 1]
        time = epoch + last * 1.0e-6
        target = recover(dest)
        rests = [r for r in leg if r["input"] >= time - 5.0e-7 and r["q"] == target]
        assert rests and leg[-1]["q"] == target and abs(leg[-1]["y"] - dest) < 1.0e-8
        changed = equal = reverse = 0
        peak = elapsed = gap = error = 0.0
        steps = [0.0]
        for a, b in zip(leg, leg[1:]):
            dt = b["actual"] - a["actual"]
            assert dt > 0
            elapsed += dt
            if a["sha"] == b["sha"]:
                equal += 1
            else:
                changed += 1
                gap = max(gap, elapsed)
                elapsed = 0.0
            actual = displacement(b["y"], a["y"])
            want = displacement(b["q"] / UNIT, a["q"] / UNIT)
            reverse += actual * want < -1.0e-9
            peak = max(peak, abs(actual))
            error = max(error, abs(actual - want))
            if dt > 1.5 / 120:
                steps.append(0.0)
            steps.append(actual)
        steps.append(0.0)
        total = sum(abs(s) for s in steps)
        yield dict(
            arm=arm,
            leg=i,
            opportunities=len(leg) - 1,
            changed=changed,
            equal=equal,
            backwards=reverse,
            max_step_px=peak,
            max_error_px=error,
            max_gap_ms=1000 * gap,
            last_step_px=abs(next(x for x in reversed(steps) if x)),
            variation=sum(abs(b - a) for a, b in zip(steps, steps[1:])) / total,
            exact_ms=(rests[0]["actual"] - time) * 1000.0,
        )


def verify(folder, tapes, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = [r for k in "ASBF" for r in stops(folder, k, tapes["A" if k == "A" else "B"][1])]
    assert len(data) == 16
    for j in range(4):
        direct = data[4 + j]
        for k in (8, 12):
            cache = data[k + j]
            assert all(
                cache[t] == direct[t]
                for t in ("opportunities", "changed", "equal", "backwards", "max_gap_ms", "exact_ms")
            )
            assert not cache["backwards"]
    with TemporaryDirectory() as d:
        path = Path(d) / "motion.csv"
        write_table(path, data)
        if write:
            (folder / path.name).write_bytes(path.read_bytes())
        else:
            assert (folder / path.name).read_bytes() == path.read_bytes()
    print(folder)
    for k in "ASBF":
        group = [r for r in data if r["arm"] == k]
        print(
            k,
            sum(r["changed"] for r in group),
            *[
                round(max(r[field] for r in group), 6)
                for field in ("max_gap_ms", "max_step_px", "last_step_px", "variation", "exact_ms")
            ],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    schedules = run.inputs()
    for folder in a.folders or [HERE / "m5", HERE / "m4"]:
        verify(folder, schedules, a.write)
