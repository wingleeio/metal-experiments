"""Find the first measured boundary beyond the 120 Hz local request interval."""

from pathlib import Path
import argparse, csv, hashlib, json, sys
from collections import Counter
from bisect import bisect_right
from math import isfinite

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surface.arrival.admission.report import read, PERIOD
from surface.arrival.phase.compare import table

STUDIES = {"direct": "NFXD", "slots": "DXMZ", "dispatch": "FDTK", "component": "FXAP"}
REASONS = ("backlog", "entry", "gate", "busy", "host", "queue", "execution")


def boundary(r, previous):
    if not r["request"]:
        return None
    deadline = r["due"] + PERIOD
    if r["code"] == 1:
        if previous > deadline:
            return "backlog"
        return "entry" if r["entry"] > deadline else "gate"
    if r["code"] == 2:
        return "busy"
    assert not r["code"]
    if r["end"] <= deadline:
        return None
    if r["start"] <= deadline:
        return "execution"
    # Host return is an upper bound on commit. No separate driver timestamp.
    if r["returned"] > deadline:
        return "host"
    return "queue"


def trace(folder, study, chip, observations=None):
    meta = json.loads((folder / "environment.json").read_text())
    assert meta["mode"] == "time"
    with (folder / "trials.csv").open() as f:
        trials = list(csv.DictReader(f))
    meter = folder / "energy.csv"
    assert hashlib.sha256(meter.read_bytes()).hexdigest() == meta["meter"]
    with meter.open() as stream:
        readings = [{k: float(x) for k, x in row.items()} for row in csv.DictReader(stream)]
    starts = [r["start"] for r in readings]
    assert all(a["start"] < a["end"] <= b["start"] for a, b in zip(readings, readings[1:]))
    for t in trials:
        if t["scenario"] != "normal":
            continue
        arm = t["arm"]
        key = "normal-" + t["block"] + "-" + arm
        f = folder / (key + ".log.gz")
        assert hashlib.sha256(f.read_bytes()).hexdigest() == meta["logs"][key]
        m, frames, events = read(f)
        previous = m["start"]
        n = 0
        for r in frames:
            cause = boundary(r, previous)
            if not r["request"]:
                previous = r["returned"] or r["decision"]
                continue
            index = bisect_right(starts, r["due"]) - 1
            raw = readings[index]
            mw = activity = None
            group = "uncovered"
            if index >= 0 and raw["end"] > r["due"] and isfinite(raw["gpu_mj"]):
                mw = raw["gpu_mj"] / (raw["end"] - raw["start"])
                group = ("under100mW", "100to1000", "1000to5000", "5000plus")[
                    bisect_right([100, 1000, 5000], mw)
                ]
                idle = raw["gpu_off_ticks"]
                ticks = idle + raw["gpu_p1_ticks"] + raw["gpu_other_ticks"]
                if ticks > 0:
                    activity = 100.0 * (1 - idle / ticks)
            if observations is not None:
                score = observations.setdefault((chip, study, arm, group), Counter())
                score.update(
                    {"requests": 1, "misses": int(cause is not None), "skips": int(r["code"] != 0)}
                )
            if cause:
                due = r["due"]
                n += 1

                def elapsed(stage):
                    return 1000 * (r[stage] - due) if r[stage] else None

                yield dict(
                    chip=chip,
                    study=study,
                    arm=arm,
                    block=int(t["block"]),
                    tick=int(r["tick"]),
                    request=int(r["request"]),
                    phase=int(t["phase"]),
                    q16=int(r["q16"]),
                    boundary=cause,
                    meter_row=index if mw is not None else None,
                    device_mw=mw,
                    active_pct=activity,
                    previous_ms=(previous - due) * 1000,
                    **{
                        k + "_ms": elapsed(k) for k in ["entry", "decision", "returned", "start", "end"]
                    },
                    execution_ms=1000 * (r["end"] - r["start"]) if r["end"] else None,
                    late_input=int(
                        r["accepted"] and events[int(r["accepted"]) - 1]["end"] > due + PERIOD
                    ),
                )
            previous = r["returned"] or r["decision"]
        assert n == int(t["missed"])


def audit(dest, write):
    all_misses = []
    scores = []
    obs = {}
    for chip in ("m4", "m5"):
        for study, arms in STUDIES.items():
            folder = (
                ROOT / "engine" if study == "component" else ROOT / "surface/arrival" / study
            ) / chip
            missed = list(trace(folder, study, chip, obs))
            all_misses += missed
            for arm in arms:
                v = [x for x in missed if x["arm"] == arm]
                counts = Counter(x["boundary"] for x in v)
                assert sum(counts[k] for k in REASONS) == len(v)
                scores.append(
                    dict(
                        chip=chip,
                        study=study,
                        arm=arm,
                        misses=len(v),
                        **{k: counts[k] for k in REASONS},
                        blocks_with_miss=len({r["block"] for r in v}),
                        highest_in_block=max(Counter(x["block"] for x in v).values(), default=0),
                        late_input=sum(x["late_input"] for x in v),
                    )
                )
    if write:
        dest.mkdir(parents=True, exist_ok=True)
    loads = []
    for (chip, study, arm, group), row in sorted(obs.items()):
        loads.append(dict(chip=chip, study=study, arm=arm, device_power=group, **row))
    assert sum(x["requests"] for x in loads) == len(scores) * 9720 and sum(
        x["misses"] for x in loads
    ) == len(all_misses)
    table(dest / "meter.csv", loads, write)
    table(dest / "normal.csv", all_misses, write)
    table(dest / "boundaries.csv", scores, write)
    print("Checked", len(scores) * 9720, "normal requests and", len(all_misses), "misses.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    audit(ROOT / "lab/metal", opts.write)
