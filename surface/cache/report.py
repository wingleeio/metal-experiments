"""Check and summarize the six equal-throughput GPU paths."""

import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "floor")]
from surface.cache.run import SEQUENCE
from work import meter, power, states, write_table

NAMES = dict(zip("ILMWTSP", ("idle", "glide", "map", "words", "tiles", "shared", "private")))


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def reconstruct(folder):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    meta = json.loads((folder / "environment.json").read_text())
    assert meta["sequence"] == SEQUENCE
    assert meta["scene"] in ("list", "cards") and meta["motion"] in ("integer", "fractional")
    samples = meter(folder)
    assert all(a["end"] == b["start"] for a, b in zip(samples, samples[1:]))
    raw = read(folder / "blocks.csv")
    assert "".join(t["path"] for t in raw) == SEQUENCE
    rows, groups = [], defaultdict(list)
    previous = 0
    for i, b in enumerate(raw, 1):
        start, end = float(b["start"]), float(b["end"])
        duration = end - start
        assert i == int(b["block"]) and previous <= start < end and int(b["thermal"]) < 2
        previous = end
        code = b["path"]
        label = NAMES[code]
        n = int(b["batches"]) * int(b["passes"])
        assert int(b["passes"]) == 16 and int(b["batches"]) == (0 if code == "I" else 800)
        assert 0 <= int(b["overruns"]) <= int(b["batches"])
        gpu, cpu = float(b["gpu_seconds"]), float(b["cpu_seconds"])
        assert 0 <= gpu <= duration and (gpu > 0) == bool(n) and cpu > 0
        cost = power(samples, start, end)
        assert "gpu_mw" in cost
        dist = states(samples, start, end)
        row = dict(
            block=i,
            label=label,
            iteration=1 + len(groups[label]),
            passes=n,
            seconds=duration,
            passes_per_s=n / duration,
            overruns=int(b["overruns"]),
            thermal=int(b["thermal"]),
            gpu_us=gpu * 1e6 / n if n else None,
            cpu_us=cpu * 1e6 / n if n else None,
            gpu_uj=cost["gpu_mw"] * 1000 * duration / n if n else None,
            gpu_on_pct=100 - dist["gpu_off_pct"] if dist else None,
            **{
                k: cost.get(k) for k in ("gpu_mw", "alt_gpu_mw", "cpu_mw", "dram_mw", "energy_coverage")
            },
        )
        rows.append(row)
        groups[label].append(row)
    summary = []
    for label, group in groups.items():
        values = dict(label=label, blocks=len(group))
        for k in group[0]:
            if k in ("label", "block", "iteration"):
                continue
            x = [q[k] for q in group]
            values[k] = None if None in x else sum(x) if k in ("passes", "overruns") else median(x)
        summary.append(values)
    pairs = []
    for ref in ("glide", "map"):
        for target, group in groups.items():
            if target in ("idle", "glide", ref):
                continue
            assert len(group) == len(groups[ref]) == 4
            for k in ("gpu_us", "cpu_us", "gpu_uj", "gpu_mw", "gpu_on_pct"):
                values = [(a[k], b[k]) for a, b in zip(groups[ref], group)]
                if any(not a or b is None for a, b in values):
                    continue
                delta = [100 * (b - a) / a for a, b in values]
                pairs.append(
                    dict(
                        reference=ref,
                        label=target,
                        metric=k,
                        blocks=len(delta),
                        lower=sum(d < 0 for d in delta),
                        median_change_pct=median(delta),
                        min_change_pct=min(delta),
                        max_change_pct=max(delta),
                    )
                )
    return {"per_block.csv": rows, "summary.csv": summary, "paired.csv": pairs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    for folder in parser.parse_args().folders:
        for name, records in reconstruct(folder).items():
            write_table(folder / name, records)
