"""Dissect observed late completions and simultaneous changes. No retimed submissions."""

from __future__ import annotations
import argparse
import csv
import gzip
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.center.report import write_table
from surface.center.run import sha

HERE = Path(__file__).resolve().parent
METRICS = ("cpu_ms", "gpu_ms", "gpu_mw", "end_mib")
STAGES = ("previous", "arrival", "slot", "host", "start", "producer", "between", "compositor")


def crossing(r, previous, limit):
    # Submission is an upper bound on the instant of the driver's commit.
    # When CPU and GPU overlap, prefer a real start time to host return.
    first = r["app_start"] or r["ca_start"]
    if r["ca_end"] <= limit:
        return None
    if previous > limit:
        return "previous"
    if r["arrive"] > limit:
        return "arrival"
    if r["begin"] > limit:
        return "slot"
    if first > limit:
        if (r["producer"] if r["app_start"] else r["composition"]) > limit:
            return "host"
        return "start"
    if r["app_start"] and r["app_end"] > limit:
        return "producer"
    if r["ca_start"] > limit:
        return "between"
    return "compositor"


def count(folder, x):
    name = f"{x['arm']}-{x['block']}"
    m = json.loads((folder / (name + ".json")).read_text())
    file = folder / (name + ".csv.gz")
    assert sha(file) == m["sha256"]
    origin = m["ticks"] / m["rate"]
    stops = dict.fromkeys(STAGES, 0)
    prev = 0
    elapsed = []
    with gzip.open(file, "rt") as f:
        for i, row in enumerate(csv.DictReader(f)):
            r = {k: float(v) for k, v in row.items()}
            assert i == r["i"]
            start = origin + r["due"]
            elapsed.append((r["ca_end"] - start) * 1000)
            reason = crossing(r, prev, start + 1.0 / 120)
            if reason:
                stops[reason] += 1
            prev = r["returned"]
    assert len(elapsed) == m["count"] and sum(stops.values()) == int(x["past_period"])
    assert stops["previous"] + stops["arrival"] == int(x["late_period"])
    return dict(
        arm=x["arm"],
        block=int(x["block"]),
        frames=len(elapsed),
        over=sum(stops.values()),
        **stops,
        largest_ms=max(elapsed),
    )


def paired(rows):
    groups = {k: [r for r in rows if r["arm"] == k] for k in "ASBF"}
    for ref, target in combinations(groups, 2):
        a, b = groups[ref], groups[target]
        assert [r["block"] for r in a] == [r["block"] for r in b] == list(map(str, range(1, 9)))

        def delta(k):
            return [float(y[k]) - float(x[k]) for x, y in zip(a, b)]

        result = dict(reference=ref, target=target, pairs=len(a))
        for name, keys in [
            ("four", METRICS),
            ("five", (*METRICS, "process_mj")),
            (
                "including_setup",
                ("cpu_with_setup_ms", "gpu_with_paint_ms", "end_mib", "gpu_mw", "process_mj"),
            ),
        ]:
            joint = [all(float(y[k]) < float(x[k]) for k in keys) for x, y in zip(a, b)]
            result[name] = sum(joint)
            result[name + "_blocks"] = " ".join(str(i + 1) for i, v in enumerate(joint) if v)
        d = delta("gpu_mw")
        omit = [median(d[:i] + d[i + 1 :]) for i in range(8)]
        by_order = [
            [v for v, x, y in zip(d, a, b) if (int(x["index"]) < int(y["index"])) == before]
            for before in (True, False)
        ]
        assert all(len(v) == 4 for v in by_order)
        yield dict(
            **result,
            power_mw=median(d),
            omit_one_min_mw=min(omit),
            omit_one_max_mw=max(omit),
            ref_first_mw=median(by_order[0]),
            target_first_mw=median(by_order[1]),
        )


def repeats(folder):
    for k in "ASBF":
        with (folder / (k + ".images.csv")).open() as f:
            frames = list(csv.DictReader(f))
        repeated = changed = 0
        worst = 0.0
        offsets = []
        for a, b in zip(frames, frames[1:]):
            if a["q16"] != b["q16"]:
                continue
            repeated += 1
            if a["sha256"] == b["sha256"]:
                continue
            changed += 1
            offsets.append(str(int(b["q16"]) / 65536))
            delta = abs(
                int(a["numerator"]) / int(a["denominator"])
                - int(b["numerator"]) / int(b["denominator"])
            )
            worst = max(worst, delta)
        yield dict(
            arm=k,
            duplicates=repeated,
            changed=changed,
            positions=" ".join(offsets),
            max_projected_micropixels=worst * 1.0e6,
        )


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with (folder / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    costs = list(paired(rows))
    stalls = [count(folder, r) for r in rows]
    out = {"joint.csv": costs, "late.csv": stalls, "repeats.csv": list(repeats(folder))}
    with TemporaryDirectory() as d:
        for name, table in out.items():
            path = Path(d) / name
            write_table(path, table)
            if write:
                (folder / name).write_bytes(path.read_bytes())
            else:
                assert (folder / name).read_bytes() == path.read_bytes(), name
    print(folder)
    for k in "ASBF":
        blocks = [r for r in stalls if r["arm"] == k]
        print(
            k,
            {name: sum(r[name] for r in blocks) for name in ("over", *STAGES)},
            round(max(r["largest_ms"] for r in blocks), 2),
        )
    for row in costs:
        print(
            row["reference"] + row["target"],
            row["four"],
            row["five"],
            row["including_setup"],
            *[
                round(row[k], 2)
                for k in (
                    "power_mw",
                    "omit_one_min_mw",
                    "omit_one_max_mw",
                    "ref_first_mw",
                    "target_first_mw",
                )
            ],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    for folder in a.folders or [HERE / "m5", HERE / "m4"]:
        verify(folder, a.write)
