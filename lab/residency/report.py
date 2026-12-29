"""Check matched device activity, timeline coverage and costs. Does not open Metal."""

import argparse
from bisect import bisect_left
from collections import defaultdict
import csv
import gzip
import hashlib
import io
import json
from math import isfinite
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PERIOD = 1 / 120
STUDIES = dict(candidate="FQ", batch="FQ", lean="FQL")
CHANNELS = ("gpu", "alt_gpu", "cpu", "dram")
COSTS = (
    "cpu_ms",
    "gpu_ms",
    "instructions",
    "process_mj",
    "end_mib",
    "peak_mib",
    "cpu_with_setup_ms",
    "gpu_with_paint_ms",
)


def checked(path, digest=None):
    data = path.read_bytes()
    if digest is not None:
        assert hashlib.sha256(data).hexdigest() == digest, path
    return data


def table(data):
    return list(csv.DictReader(io.StringIO(data.decode())))


def series(rows):
    return [{k: float(x) for k, x in r.items()} for r in rows]


def moving_windows(plan):
    """Exclusive ends. A stationary or missing request breaks the run."""
    spans = []
    previous = None
    for tick, value in plan:
        if value % 65536 == 0 and previous is not None and value != previous:
            if spans and spans[-1][1] == tick:
                spans[-1][1] += 1
            else:
                spans.append([tick, tick + 1])
        previous = value
    return [(a, b) for a, b in spans if b - a >= 120]


def select(samples, windows, pad):
    return [
        r for r in samples if any(a + pad <= r["start"] and r["end"] <= b - pad for a, b in windows)
    ]


def intervals(samples, commands):
    assert samples
    activity = ["gpu_off_ticks", "gpu_p1_ticks", "gpu_other_ticks"]
    starts = [a for a, b in commands]
    assert commands == sorted(commands)
    off = conflict = zero = 0
    for r in samples:
        assert all(isfinite(r[k]) and r[k] >= 0 for k in activity)
        duration = r["end"] - r["start"]
        assert duration > 0 and abs(sum(r[k] for k in activity) / 24e6 - duration) < 0.03
        if r["gpu_other_ticks"] + r["gpu_p1_ticks"] == 0:
            off += 1
            zero += r["gpu_mj"] == 0
            j = bisect_left(starts, r["start"])
            while j < len(commands) and starts[j] < r["end"]:
                conflict += commands[j][1] <= r["end"]
                j += 1
    seconds = sum(r["end"] - r["start"] for r in samples)
    result = dict(samples=len(samples), seconds=seconds, all_off=off, zero_off=zero, conflict=conflict)
    result.update({k: int(sum(r[k] for r in samples)) for k in activity})
    result["active_pct"] = active([result])
    for c in CHANNELS:
        values = [r[c + "_mj"] for r in samples]
        available = all(isfinite(x) and x >= 0 for x in values)
        assert c != "gpu" or available
        result[c + "_mj"] = sum(values) if available else ""
        result[c + "_mw"] = sum(values) / seconds if available else ""
    return result


def active(group):
    off = sum(r["gpu_off_ticks"] for r in group)
    on = sum(r["gpu_p1_ticks"] + r["gpu_other_ticks"] for r in group)
    assert off + on > 0
    return 100 * on / (off + on)


def metered(group, field):
    values = [r[field + "_mj"] for r in group]
    if any(x == "" for x in values) or (field != "gpu" and not max(values)):
        return ""
    return sum(values) / sum(r["seconds"] for r in group)


def blocks(folder, chip, study, arms, ending):
    m = json.loads(checked(folder / "environment.json"))
    assert m["status"] == 0 and m["mode"] == "time"
    samples = series(table(checked(folder / "energy.csv", m["meter"])))
    assert all(abs(a["end"] - b["start"]) < 1e-6 for a, b in zip(samples, samples[1:]))
    results = table(checked(folder / "trials.csv"))
    assert len(results) == 48
    summary = {(int(r["block"]), r["arm"]): r for r in results if r["scenario"] == "normal"}
    images = {}
    for arm in arms:
        data = table(checked(folder / (arm + ".csv"), m["checks"][arm]["sha256"]))
        images[arm] = {int(r["q16"]): r["sha256"] for r in data}
        expected = checked(
            ROOT / "engine" / "candidate" / chip / (("Q" if arm == "L" else arm) + ".csv")
        )
        assert data == table(expected)
        assert all(images["F"][q] == v for q, v in images[arm].items() if not q % 65536)
    for order, (load, n, phase, arm) in enumerate(m["schedule"]):
        if load != "normal" or arm not in arms:
            continue
        trial = summary[n, arm]
        name = f"normal-{n}-{arm}"
        raw = checked(folder / (name + ".log.gz"), m["logs"][name])
        header, stream = gzip.decompress(raw).split(b"\n", 1)
        meta = json.loads(header)
        assert meta["phase"] == phase == int(trial["phase"]) and meta["arm"] == arm
        assert int(trial["thermal"]) == meta["thermal"]
        rows = series(table(stream.split(b"EVENTS\n")[0]))
        requested = [r for r in rows if r["request"]]
        plan = [(int(r["tick"]), int(r["q16"])) for r in requested]
        assert len(plan) == 1215 and len(set(t for t, _ in plan)) == 1215
        assert all(q in images[arm] for t, q in plan)
        assert all(abs(r["due"] - meta["zero"] - PERIOD * r["tick"]) < 2e-8 for r in requested)
        spans = moving_windows(plan)
        assert spans
        digest = hashlib.sha256(str(plan).encode()).hexdigest()
        commands = sorted((r["start"], r["end"]) for r in rows if r["end"])
        assert all(a > 0 and b >= a for a, b in commands)
        assert len(commands) == int(trial["commands"])
        through = ending[chip, study, arm, n]
        assert len(through) == 4

        def evaluate(kind, chosen, samples):
            late = sum(
                bool(r["code"]) or max(r["returned"], r["end"]) > r["due"] + PERIOD for r in chosen
            )
            submitted = sum(bool(r["end"]) for r in chosen)
            totals = intervals(samples, commands)
            if kind == "run":
                assert late == int(trial["missed"])
                assert abs(totals["gpu_mw"] - float(trial["gpu_mw"])) < 1e-5
                assert abs(totals["active_pct"] - float(trial["active_gpu_pct"])) < 1e-5
                assert abs(totals["seconds"] - float(trial["measured_seconds"])) < 1e-5
                assert abs(totals["gpu_mj"] - float(trial["measured_gpu_mj"])) < 1e-4
                costs = {k: float(trial[k]) for k in COSTS}
                costs.update(
                    lost=sum(int(d["lost"]) for d in through),
                    longer=sum(int(d["gap"]) > int(d["ideal_gap"]) for d in through),
                    later=sum(int(d["extra_ticks"]) > 0 for d in through),
                )
            else:
                assert arm == "F" or submitted == 0
                assert len(chosen) == sum(b - a for a, b in spans)
                costs = {k: "" for k in COSTS + ("lost", "longer", "later")}
            return dict(
                chip=chip,
                study=study,
                block=n,
                arm=arm,
                phase=phase,
                order=order + 1,
                thermal=meta["thermal"],
                scope=kind,
                schedule=digest,
                ticks=" ".join(f"{a}-{b}" for a, b in spans) if kind == "whole" else "",
                requests=len(chosen),
                missed=late,
                commands=submitted,
                **totals,
                **costs,
            )

        yield evaluate("run", requested, select(samples, [(meta["start"], meta["end"])], 0))
        windows = [(meta["zero"] + a * PERIOD, meta["zero"] + b * PERIOD) for a, b in spans]
        values = [select(samples, [w], 3 * PERIOD) for w in windows]
        assert all(values)
        whole = [r for r in requested if any(a <= r["tick"] < b for a, b in spans)]
        yield evaluate("whole", whole, [r for group in values for r in group])


def score(chip, study, arm, scope, entries):
    runs = [
        r
        for r in entries
        if r["chip"] == chip and (study == "all" or r["study"] == study) and r["scope"] == scope
    ]
    left = [r for r in runs if r["arm"] == "F"]
    right = [r for r in runs if r["arm"] == arm]

    def key(r):
        return r["study"], r["block"]

    pairs = list(zip(sorted(left, key=key), sorted(right, key=key)))
    assert len(left) == len(right) == len(pairs) == (24 if study == "all" else 8)
    assert all(
        key(x) == key(y)
        and x["phase"] == y["phase"]
        and x["schedule"] == y["schedule"]
        and x["ticks"] == y["ticks"]
        and x["requests"] == y["requests"]
        for x, y in pairs
    )

    def delta(group):
        x, y = zip(*group)
        return metered(y, "gpu") - metered(x, "gpu")

    changes = [y["gpu_mw"] - x["gpu_mw"] for x, y in pairs]
    sensitivity = [delta(pairs[:i] + pairs[i + 1 :]) for i in range(len(pairs))]
    orders = [
        [y["gpu_mw"] - x["gpu_mw"] for x, y in pairs if (x["order"] < y["order"]) == f]
        for f in (True, False)
    ]
    assert len(orders[0]) == len(orders[1])
    row = dict(
        chip=chip,
        study=study,
        arm=arm,
        scope=scope,
        pairs=len(pairs),
        pooled_change_mw=delta(pairs),
        median_change_mw=median(changes),
        first_F_mw=median(orders[0]),
        last_F_mw=median(orders[1]),
        omit_low_mw=min(sensitivity),
        omit_high_mw=max(sensitivity),
        lower_mw=sum(d < 0 for d in changes),
        lower_active=sum(y["active_pct"] < x["active_pct"] for x, y in pairs),
        lower_energy=sum(y["gpu_mj"] < x["gpu_mj"] for x, y in pairs),
    )
    for label, group in [("ref", left), ("test", right)]:
        for k in (
            "requests",
            "missed",
            "commands",
            "samples",
            "seconds",
            "gpu_mj",
            "all_off",
            "zero_off",
            "conflict",
        ):
            row[f"{label}_{k}"] = sum(r[k] for r in group)
        row[f"{label}_active_pct"] = active(group)
        for field in CHANNELS:
            row[f"{label}_{field}_mw"] = metered(group, field)
        for k in ("lost", "longer", "later"):
            row[f"{label}_{k}"] = sum(r[k] for r in group) if scope == "run" else ""
    row["same_thermal"] = sum(x["thermal"] == y["thermal"] for x, y in pairs)
    row["active_pp"] = row["test_active_pct"] - row["ref_active_pct"]
    row["median_active_pp"] = median(y["active_pct"] - x["active_pct"] for x, y in pairs)
    for k in COSTS:
        row[k + "_pct"] = median(100 * (y[k] / x[k] - 1) for x, y in pairs) if scope == "run" else ""
        row[k + "_lower"] = sum(y[k] < x[k] for x, y in pairs) if scope == "run" else ""
    if scope == "run":
        savings = [
            y["gpu_mw"] < x["gpu_mw"] and all(y[k] < x[k] for k in ("gpu_ms", "cpu_ms", "end_mib"))
            for x, y in pairs
        ]
        row["all_four"] = sum(savings)
        row["with_peak"] = sum(s and y["peak_mib"] < x["peak_mib"] for s, (x, y) in zip(savings, pairs))
        row["with_timing"] = sum(
            s and y["peak_mib"] < x["peak_mib"] and y["missed"] == y["lost"] == y["later"] == 0
            for s, (x, y) in zip(savings, pairs)
        )
    else:
        row.update(all_four="", with_peak="", with_timing="")
    return row


def output(name, rows, write):
    f = io.StringIO()
    w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in r.items()})
    path = HERE / (name + ".csv")
    data = f.getvalue().encode()
    if write:
        path.write_bytes(data)
    else:
        assert path.read_bytes() == data, path


def check():
    example = [(i, i * 65536) for i in range(121)]
    assert moving_windows(example) == [(1, 121)]
    assert not moving_windows(example[:-1])
    for plan in [
        example[:40] + example[41:],
        example[:40] + [(40, 1)] + example[41:],
        example[:40] + [(40, 39 * 65536)] + example[41:],
    ]:
        assert not moving_windows(plan)
    rows = [
        dict(
            start=i,
            end=i + 1,
            gpu_off_ticks=24000000,
            gpu_p1_ticks=0,
            gpu_other_ticks=0,
            gpu_mj=0,
            alt_gpu_mj=0,
            cpu_mj=0,
            dram_mj=0,
        )
        for i in range(4)
    ]
    assert select(rows, [(0, 4)], 0.1) == rows[1:3]
    a = intervals(rows, [(0.0, 0.5), (0.9, 1.3)])
    assert a["conflict"] == 1 and a["all_off"] == 4 and a["active_pct"] == 0
    assert metered([a], "cpu") == "" and metered([a], "gpu") == 0
    rows[-1].update(gpu_mj=80, gpu_off_ticks=0, gpu_p1_ticks=24000000)
    b = intervals(rows, [])
    assert b["active_pct"] == 25 and b["gpu_mw"] == 20


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    opt = parser.parse_args()
    check()
    ending = defaultdict(list)
    for row in table(checked(HERE.parent / "playout" / "endings.csv")):
        if (row["scenario"], row["width"], row["budget"]) == ("normal", "250", "period"):
            ending[row["chip"], row["study"], row["arm"], int(row["block"])].append(row)
    entries = []
    totals = []
    for chip in ("m4", "m5"):
        for study, arms in STUDIES.items():
            entries.extend(blocks(ROOT / "engine" / study / chip, chip, study, arms, ending))
        assert len({r["schedule"] for r in entries if r["chip"] == chip}) == 1
        for study, arms in [*STUDIES.items(), ("all", "FQ")]:
            for arm in arms[1:]:
                for scope in ("run", "whole"):
                    row = score(chip, study, arm, scope, entries)
                    totals.append(row)
                    print(
                        chip,
                        study,
                        arm,
                        scope,
                        round(row["pooled_change_mw"], 2),
                        "mW",
                        round(row["active_pp"], 2),
                        "pp",
                        row["test_missed"],
                        "missed",
                        row["ref_conflict"] + row["test_conflict"],
                        "meter conflicts",
                    )
    assert len(entries) == 224 and len(totals) == 20
    output("intervals", entries, opt.write)
    output("summary", totals, opt.write)


if __name__ == "__main__":
    main()
