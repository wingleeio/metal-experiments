#!/usr/bin/env python3
"""Describe slowdown and residual distance after the last packet on fixed-refresh trials."""

from pathlib import Path
from statistics import median
from collections import defaultdict
import argparse, csv, gzip, json
from score import ROOT, sha, displacement
from analyze import write_table, positive
from gesture import packets, windows


def tail(meta, frames, events):
    epoch, hz = meta["epoch"], meta["hz"]
    shown = positive([r for r in frames if r["commit"] and r["measured"]])
    results = []
    for leg, (first, stop, last, dest) in enumerate(windows(events), 1):
        rows = [
            r
            for r in shown
            if first <= (r["sampled"] - epoch) * 1e6 < stop and int(r["event_flags"]) & 1
        ]
        before = [r for r in shown if rows and r["i"] < rows[0]["i"]]
        seq = before[-1:] + rows
        profile = [0.0]
        gap_count = 0
        irregular = 0
        for a, b in zip(seq, seq[1:]):
            periods = (b["actual"] - a["actual"]) * hz
            if periods > 1.5:
                profile.append(0.0)
                gap_count += 1
            if periods < 0.8 or abs(periods - round(periods)) > 0.2:
                irregular += 1
            profile.append(displacement(b["visual_offset"], a["visual_offset"]))
        profile.append(0.0)
        travel = sum(map(abs, profile))
        variation = sum(abs(b - a) for a, b in zip(profile, profile[1:]))
        # A crossing is credited only if the packet has been sampled and
        # every subsequent reported distance stays within the tolerance.
        remaining = 0.0
        when = {}
        for r in reversed(rows):
            remaining = max(remaining, abs(displacement(dest, r["visual_offset"])))
            if round((r["input"] - epoch) * 1e6) < last:
                break
            for k, limit in (("half_ms", 0.5), ("quarter_ms", 0.25), ("pixel_unit_ms", 1 / 65536)):
                if remaining <= limit:
                    when[k] = (r["actual"] - epoch - last * 1e-6) * 1000
        results.append(
            dict(
                trial=meta["trial"],
                label=meta["label"],
                leg=leg,
                positive=len(rows),
                preceding=int(bool(before)),
                interrupted_intervals=gap_count,
                irregular=irregular,
                travel=travel,
                variation_per_px=variation / travel if travel else None,
                half_ms=when.get("half_ms"),
                quarter_ms=when.get("quarter_ms"),
                pixel_unit_ms=when.get("pixel_unit_ms"),
            )
        )
    return results


def analyze(folder, write=True):
    records = []
    by = defaultdict(list)
    for p in sorted(folder.glob("*-*.json")):
        m = json.loads(p.read_text())
        path = m["args"][m["args"].index("--replay-motion") + 1]
        assert path in ("lab/fixtures/continuous.csv", "lab/fixtures/mixed.csv")
        gz = p.with_suffix(".csv.gz")
        assert sha(gz) == m["trace_sha256"]
        with gzip.open(gz, "rt") as f:
            rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        scored = tail(m, rows, packets(ROOT / path))
        assert len(scored) == 4
        records.extend(scored)
        by[m["label"]].extend(scored)
    data = []
    for name, group in sorted(by.items()):
        row = dict(
            label=name,
            stops=len(group),
            missing_predecessor=sum(not r["preceding"] for r in group),
            interrupted_intervals=sum(r["interrupted_intervals"] for r in group),
            irregular=sum(r["irregular"] for r in group),
        )
        for k in ["variation_per_px", "half_ms", "quarter_ms", "pixel_unit_ms"]:
            v = [r[k] for r in group if r[k] is not None]
            row[k + "_samples"] = len(v)
            row[k + "_median"] = median(v) if v else None
            row[k + "_max"] = max(v, default=None)
        data.append(row)
    tables = {"residuals.csv": records, "finish.csv": data}
    if write:
        for name, rows in tables.items():
            write_table(folder / name, rows)
    return tables


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    for r in analyze(p.parse_args().folder)["finish.csv"]:
        print(r)
