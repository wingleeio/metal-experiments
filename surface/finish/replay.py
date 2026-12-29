"""Apply the native endpoint choices to recorded sampling opportunities."""

from __future__ import annotations
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / s) for s in ("floor", "lab", "scripts")]
from stop_pixels import recover, UNIT
from score import sha, displacement
from gesture import packets, windows
from analyze import write_table, positive

ARMS = ["extended", "immediate", "limit40", "limit50", "limit75", "finish", "taper"]
NAMES = ("cards", "list", "wide")
OLD = ROOT / "surface"
FIX = ROOT / "lab/fixtures"


def trials():
    for which, relative in (
        ("direct", "baseline/data/cards"),
        ("list", "stop/data/contact0"),
        ("cards", "stop/data/contact1"),
        ("irregular", "stop/data/mixed1"),
        ("placement", "placement/data/contact"),
        ("paint0", "paint/data/contact0"),
        ("paint1", "paint/data/contact1"),
    ):
        base = OLD / relative
        for p in sorted(base.glob("*-*.json")):
            m = json.loads(p.read_text())
            a = m["args"]
            if "extend" not in a or "surface" in a:
                continue
            assert not m["errors"] and not m["unknown"] and not m["exit_status"]
            assert ("split" in a or "demand" in a) and "replay" in a and m["hz"] == 120
            name = which + "_" + p.stem
            scene = "cards" if "--cards" in a else "wide" if m["width"] == 1531 else "list"
            path = p.with_suffix(".csv.gz")
            assert sha(path) == m["trace_sha256"]
            with gzip.open(path, "rt") as f:
                rows = [
                    {k: float(v) for k, v in t.items()} for t in csv.DictReader(f) if float(t["commit"])
                ]
            assert sum(r["measured"] for r in rows) == m["submitted"]
            yield which, name, scene, m, rows


def apply(native):
    for batch, (group, name, scene, meta, frames) in enumerate(trials(), 1):
        driven = "demand" in meta["args"]
        now = "sampled" if driven else "target"
        epoch = meta["epoch"]
        lines = []
        for r in frames:
            source = recover(r["source_offset"]) / UNIT
            stamp = epoch + round((r["input"] - epoch) * 1e6) * 1e-6
            ticks = round(r[now] * 24000000)
            assert abs(ticks - r[now] * 24000000) <= 0.014
            clock = ticks / 24000000
            lines.append(f"1 120 {stamp:.17g} {clock:.17g} {source:.17g} {int(r['event_flags'])}\n")
        out = subprocess.check_output([native], input="".join(lines), text=True).splitlines()
        assert len(out) == len(frames)
        check = Counter()
        for r, line in zip(frames, out):
            a = list(map(int, line.split()))
            assert len(a) == 2 * len(ARMS)
            old = recover(r["visual_offset"])
            check["total"] += 1
            check["changed"] += old != a[0]
            check["pending"] += r["settling"] != a[1]
            check["worst"] = max(
                check["worst"], abs(round(displacement(a[0] / UNIT, old / UNIT) * UNIT))
            )
            r["variants"] = dict(zip(ARMS, zip(a[::2], a[1::2])))
            if int(r["event_flags"]) & 5 != 5:
                assert len(set(r["variants"].values())) == 1, (name, r["i"])
        yield group, name, scene, meta, frames, check


def segments(native):
    audit = []
    examples = []
    for group, name, scene, m, frames, check in apply(native):
        epoch = m["epoch"]
        assert not (check["changed"] or check["pending"] or check["worst"]), (name, check)
        kind = (
            "demand"
            if "demand" in m["args"]
            else "private"
            if "--prepaint" in m["args"]
            else "dynamic"
            if "--doc-hz" in m["args"]
            else "split"
        )
        path = FIX / ("mixed.csv" if group == "irregular" else "continuous.csv")
        events = packets(path)
        assert m["inputs"] == len(events)
        audit.append(
            dict(trial=name, group=group, scene=scene, renderer=kind, submitted=m["submitted"], **check)
        )
        seen = 0
        for i, (a, b, last, dest) in enumerate(windows(events), 1):
            leg = [
                r
                for r in frames
                if r["measured"]
                and int(r["event_flags"]) & 1
                and a <= (r["sampled"] - epoch) * 1.0e6 < b
            ]
            assert leg
            updates = [r for r in leg if int(r["event_flags"]) & 4]
            assert updates and all(r["shown"] for r in leg)
            prior = next(r for r in reversed(frames) if r["i"] < leg[0]["i"] and r["actual"] > 0)
            assert all(r["source_offset"] == dest for r in updates)
            before = next(r for r in reversed(frames) if r["i"] < updates[0]["i"])
            ahead = abs(displacement(dest, before["visual_offset"]))
            t0 = epoch + last / 1.0e6
            for k in ARMS:
                exact = (recover(dest), 0)
                offered = [r for r in updates if r["variants"][k] == exact]
                success = [r for r in offered if r["actual"] > 0]
                shown = positive(leg)
                assert shown and all(p["actual"] < q["actual"] for p, q in zip([prior] + shown, shown))
                # The cost comparison is separate. Never create a retry or
                # assume an unpublished drawable reached the screen.
                record = dict(
                    trial=name,
                    group=group,
                    scene=scene,
                    renderer=kind,
                    leg=i,
                    path=k,
                    last_us=last,
                    remainder_px=ahead,
                    old_submits=len(leg),
                    terminal=len(updates),
                    terminal_zero=sum(t["actual"] <= 0 for t in updates),
                    terminal_first_ms=(updates[0]["sampled"] - t0) * 1000,
                    first_exact_zero=int(bool(offered) and not offered[0]["actual"]),
                    resolved=int(bool(success)),
                    exact_ms=1000 * (success[0]["actual"] - t0) if success else None,
                    attempts=1 + updates.index(offered[0]) if offered else None,
                    consumed=1 + updates.index(success[0]) if success else None,
                    unused=sum(
                        t["i"] > success[0]["i"] and t["generation"] == success[0]["generation"]
                        for t in updates
                    )
                    if success
                    else 0,
                )
                half = None
                for r in reversed(shown):
                    if (
                        r["input"] + 5.0e-7 < t0
                        or abs(displacement(dest, r["variants"][k][0] / UNIT)) > 0.5
                    ):
                        break
                    half = (r["actual"] - t0) * 1000
                record["half_ms"] = half
                timeline = [(r["actual"], r["variants"][k][0]) for r in [prior] + shown]
                examples.append((record, timeline))
            seen += 1
        assert seen == 4
    return audit, examples


def uniforms(examples):
    return {s: sorted({q for rec, ts in examples if rec["scene"] == s for _, q in ts}) for s in NAMES}


def save_offsets(examples, folder):
    folder.mkdir(exist_ok=True, parents=True)
    for s, ids in uniforms(examples).items():
        (folder / (s + ".txt")).write_text("".join(f"{q}\n" for q in ids))
        print(s, len(ids))
