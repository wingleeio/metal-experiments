#!/usr/bin/env python3
"""Compare whole matched blocks, keeping sign, magnitude and launch order separate."""

from collections import defaultdict
from pathlib import Path
from statistics import median
import argparse

from work import summarize, write_table


def paired(rows, reference, candidate, name, fields):
    groups = defaultdict(dict)
    for i, r in enumerate(rows):
        key = r[name]
        if key not in (reference, candidate):
            continue
        assert key not in groups[r["round"]]
        groups[r["round"]][key] = (i, r)
    if not groups or any(set(v) != {reference, candidate} for v in groups.values()):
        raise ValueError("Both treatments must appear once in each round.")
    result = []
    for key in fields:
        base, new, delta = [], [], []
        by_order = defaultdict(list)
        for g in groups.values():
            ia, a = g[reference]
            ib, b = g[candidate]
            if a.get(key) is None or b.get(key) is None:
                continue
            base.append(a[key])
            new.append(b[key])
            delta.append(b[key] - a[key])
            by_order[ia < ib].append(delta[-1])
        if not delta:
            continue
        rel = [100 * d / v for v, d in zip(base, delta) if v > 0]
        result.append(
            dict(
                reference=reference,
                candidate=candidate,
                metric=key,
                pairs=len(delta),
                lower=sum(d < 0 for d in delta),
                equal=delta.count(0),
                baseline=median(base),
                treatment=median(new),
                delta=median(delta),
                min_delta=min(delta),
                max_delta=max(delta),
                ref_first_delta=median(by_order[True]) if by_order[True] else None,
                ref_last_delta=median(by_order[False]) if by_order[False] else None,
                paired_pct=median(rel) if len(rel) == len(delta) else None,
            )
        )
    return result


def costs(folder, reference, candidate):
    if (folder / "manifest.json").exists():
        rows = summarize(folder)["per_block.csv"]
        keys = "gpu_us cpu_us gpu_mw dram_mw cpu_mw gross_uj above_idle_uj gpu_off_pct overruns".split()
        return paired(rows, reference, candidate, "path", keys)
    import report

    return visible(report.process(folder)["trials.csv"], reference, candidate)


def visible(trials, reference, candidate):
    import report

    # Scale the observed machine rate to the actual elapsed measurement
    # interval. This estimates energy per positive report including the
    # failed work and the rest of the GPU. Missing evidence stays missing.
    def charged(t):
        if t.get("evidence") != "drawable" or not t.get("positive") or not t.get("gpu_mw"):
            return None
        return t["gpu_mw"] * 1000 * t["seconds"] / t["positive"]

    rows = [dict(t, gross_uj_per_positive=charged(t)) for t in trials]
    fields = [*report.MEDIANS, *report.MAXIMA, *report.TOTALS, "gross_uj_per_positive"]
    return paired(rows, reference, candidate, "label", fields)


def comparisons(suite, trials):
    if suite in ("api0", "api1"):
        pairs = [("linear4", "map4"), ("classic", "map4"), ("map4", "pinned")]
    elif suite in ("sync0", "sync1"):
        pairs = [
            ("original", "map"),
            ("map", "latency2"),
            ("original2", "latency2"),
            ("map", "classic"),
            ("original", "original2"),
        ]
    elif suite in ("rail0", "rail1"):
        pairs = [("original", "map")]
    else:
        return {}
    return {f"{a}-{b}.csv": visible(trials, a, b) for a, b in pairs}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("reference")
    p.add_argument("candidate")
    p.add_argument("--save", type=Path)
    args = p.parse_args()
    differences = costs(args.folder, args.reference, args.candidate)
    if args.save:
        write_table(args.save, differences)
    else:
        for r in differences:
            print(
                f"{r['metric']:24s} {r['baseline']:10.3f} -> {r['treatment']:10.3f}   paired {r['delta']:+8.3f}   lower {r['lower']}/{r['pairs']}"
            )
