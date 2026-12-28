#!/usr/bin/env python3
"""Diagnostic only. Does a separate, minimal Metal surface miss the same refresh?"""

import argparse
from bisect import bisect_left
import csv
import gzip
import json
from pathlib import Path
from statistics import median
import subprocess as sp
from score import ROOT, sha, judge
from analyze import write_table

# Counterbalance the order of the display assignments. The presenter under
# test stays on one display. The probe is always in a nonoverlapping corner.
ORDER = [0, 1, 1, 0, 1, 0, 0, 1]
LAGS = [-127, -83, -47, -23, 23, 47, 83, 127]


def run(folder, seconds, single, mirror=False):
    subject = int(mirror)
    folder.mkdir(parents=True, exist_ok=False)
    exe = ROOT / "build/scroll"
    screens = sp.check_output([ROOT / "build/display"], text=True)
    if not single and screens.count(" maxHz ") < 2:
        raise SystemExit("Use --single with one display.")
    screenlist = [s for s in screens.splitlines() if " maxHz " in s]
    for s in screenlist[: 1 if single else 2]:
        if "asleep 0" not in s or "maxHz 120 " not in s:
            raise SystemExit("Wake a 120 Hz display first.")
    if (
        float(screenlist[subject].split("size pts ")[1].split()[0])
        * float(screenlist[subject].split(" scale ")[1].split()[0])
        < 2400
    ):
        raise SystemExit("Use a wider screen for the two panels.")
    plan = {
        "order": [0] * 4 if single else [x ^ subject for x in ORDER],
        "subject": subject,
        "list_first": mirror,
        "display": screens,
        "seconds": seconds,
        "lag_slots": LAGS,
        "executable": sha(exe),
        "shader": sha(exe.with_name("scroll.metallib")),
        "sources": {
            str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / "src").glob("*")) if p.is_file()
        },
    }
    (folder / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    for i, display in enumerate(plan["order"], 1):
        tasks = {}
        try:
            pair = [
                (
                    "probe",
                    [
                        "--screen",
                        str(display),
                        "--mode",
                        "clear",
                        "--left",
                        "--width",
                        "800",
                        "--height",
                        "32",
                    ],
                ),
                ("list", ["--screen", str(subject), "--metal4"]),
            ]
            if mirror:
                pair.reverse()
            for name, flags in pair:
                key = f"{name}-{i:02}"
                raw = folder / (key + ".csv")
                args = ["--seconds", str(seconds), "--warmup", "1", "--hz", "120", *flags]
                task = sp.Popen([exe, "--csv", raw, *args], stdout=sp.PIPE, text=True)
                tasks[key] = (name, task, args, raw)
            failed = False
            for key, (name, proc, args, raw) in tasks.items():
                stdout, _ = proc.communicate(timeout=seconds + 35)
                meta = json.loads(stdout)
                gz = raw.with_suffix(".csv.gz")
                gz.write_bytes(gzip.compress(raw.read_bytes(), compresslevel=4))
                raw.unlink()
                meta.update(
                    label=name,
                    iteration=i,
                    trial=key,
                    args=args,
                    exit_status=proc.returncode,
                    trace_sha256=sha(gz),
                    windowserver_whole_run_pct=None,
                )
                (folder / (key + ".json")).write_text(json.dumps(meta, indent=2) + "\n")
                print(
                    key,
                    "screen",
                    meta["screen"],
                    "positive",
                    meta["positive"],
                    "zero",
                    meta["zero"],
                    flush=True,
                )
                failed |= proc.returncode != 0
            if failed:
                raise SystemExit("Invalid diagnostic window")
        finally:
            for name, proc, args, raw in tasks.values():
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=8)


def match(a, b, hz, lag):
    # Nearest actual target time, within half a period. Missing callbacks are
    # excluded rather than imputed. Each probe sample may be used at most once.
    times = [w["target"] for w in b]
    used = -1
    for x in a:
        t = x["target"] + lag / hz
        j = bisect_left(times, t)
        available = [k for k in (j - 1, j) if used < k < len(times)]
        if not available:
            continue
        k = min(available, key=lambda n: abs(times[n] - t))
        if abs(times[k] - t) * hz > 0.5:
            continue
        used = k
        yield x, b[k]


def analyze(folder, write=True):
    plan = json.loads((folder / "plan.json").read_text())
    assert plan["lag_slots"] == LAGS
    results = []
    for i, display in enumerate(plan["order"], 1):
        rows = {}
        for label in ["probe", "list"]:
            path = folder / f"{label}-{i:02}.json"
            meta = json.loads(path.read_text())
            assert (
                meta["screen"] == (display if label == "probe" else plan.get("subject", 0))
                and meta["hz"] == 120
            )
            assert meta["label"] == label and meta["iteration"] == i
            gz = path.with_suffix(".csv.gz")
            assert sha(gz) == meta["trace_sha256"]
            with gzip.open(gz, "rt") as f:
                r = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
            judge(meta, r, [])
            rows[label] = [v for v in r if v["measured"] and v["commit"] and v["shown"]]
        a, b = rows["list"], rows["probe"]
        pairs = list(match(a, b, 120, 0))
        if len(pairs) < 0.8 * plan["seconds"] * 120:
            raise ValueError("Insufficient overlap")
        probe = sum(y["actual"] == 0 for x, y in pairs)
        lost = sum(x["actual"] == 0 for x, y in pairs)
        both = sum(x["actual"] == y["actual"] == 0 for x, y in pairs)
        # Shift controls share the same interior set of list targets.
        inner = [
            x
            for x in a
            if b[0]["target"] + max(LAGS) / 120 <= x["target"] <= b[-1]["target"] - max(LAGS) / 120
        ]
        align = []
        for lag in [0, *LAGS]:
            p = list(match(inner, b, 120, lag))
            align.append(
                (
                    sum(x["actual"] == y["actual"] == 0 for x, y in p),
                    sum(x["actual"] == 0 for x, y in p),
                )
            )
        results.append(
            dict(
                trial=i,
                probe_screen=display,
                pairs=len(pairs),
                list_zero=lost,
                probe_zero=probe,
                both_zero=both,
                expected_if_independent=lost * probe / len(pairs),
                median_target_skew_us=median(abs(x["target"] - y["target"]) * 1e6 for x, y in pairs),
                inner_both=align[0][0],
                inner_lost=align[0][1],
                shifted_both=sum(y[0] for y in align[1:]),
                shifted_lost=sum(y[1] for y in align[1:]),
            )
        )
    if write:
        write_table(folder / "pairs.csv", results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--measure", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--single", action="store_true")
    modes.add_argument(
        "--mirror", action="store_true", help="Put the list on display 1 and launch it first."
    )
    parser.add_argument("--seconds", type=float, default=8)
    o = parser.parse_args()
    if o.measure:
        if not 5 <= o.seconds <= 60:
            parser.error("Choose a duration from 5 to 60 seconds.")
        run(o.folder, o.seconds, o.single, o.mirror)
    results = analyze(o.folder)
    for j in sorted({x["probe_screen"] for x in results}):
        subset = [x for x in results if x["probe_screen"] == j]
        print(
            j,
            {
                k: sum(r[k] for r in subset)
                for k in (
                    "pairs",
                    "list_zero",
                    "probe_zero",
                    "both_zero",
                    "inner_both",
                    "inner_lost",
                    "shifted_both",
                    "shifted_lost",
                )
            },
        )
