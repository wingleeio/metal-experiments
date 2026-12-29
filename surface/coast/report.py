"""Verify actual, equally paced CARenderer workload costs and identical poses."""

from __future__ import annotations
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.coast import cost
from surface.tile.rank import checked_sources
from surface.compact.report import meter, power, states, quantile, MIB, write_table

METRICS = """mutations cpu_ms instructions process_mj gpu_mw gpu_mj gpu_on_pct
mutation_ms mutation_p99_us composition_ms composition_p99_us path_ms path_p99_us start_error_p99_us
end_mib peak_mib cached_mib""".split()


def trial(folder, index, block, scene, code, tapes, raw, previous):
    name = f"{scene}-{code}-{block}"
    m = json.loads((folder / (name + ".json")).read_text())
    assert (m["trial"], m["index"], m["block"], m["scene"], m["method"]) == (
        name,
        index,
        block,
        scene,
        code,
    )
    path = folder / (name + ".csv.gz")
    assert cost.sha(path) == m["sha256"] and m["begin"] > previous
    with gzip.open(path, "rt") as f:
        calls = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    _, expected = tapes[scene]
    count = len(expected)
    assert len(calls) == m["frames"] == count and expected[-1][1] + 1 == m["episodes"]
    assert m["last"] == expected[-1][-1]
    start = m["begin"]
    seconds = m["end"] - start
    assert 0 <= m["thermal"] < 2 and not m["status"] and start < m["drained"] <= m["end"]
    assert (
        seconds >= count / 120.0 - 1.0e-5
        and 0 < m["cpu_s"] < seconds
        and min(m["energy_nj"], m["instructions"]) > 0
    )
    assert min(m["paint_cpu_s"], m["paint_gpu_s"], m["image_bytes"]) > 0
    assert all(0 < m[k + "_bytes"] <= m["peak_bytes"] for k in ("cache", "start", "end"))
    previous = start
    late = []
    ready = []
    mutations = []
    comp = []
    all_work = []
    for r, (i, episode, key, knot, _) in zip(calls, expected):
        assert all(math.isfinite(v) for v in r.values())
        assert (r["i"], r["episode"], r["case"], r["knot"]) == (i, episode, key, knot)
        assert r["mutated"] == int(code == "M" or knot == 0)
        assert previous <= r["sample"] <= r["ready"] <= r["returned"] <= m["drained"]
        previous = r["returned"]
        late.append((r["sample"] - start - i / 120.0) * 1.0e6)
        ready.append((r["returned"] - start - (i + 1) / 120.0) * 1.0e6)
        if r["mutated"]:
            mutations.append((r["ready"] - r["sample"]) * 1.0e6)
        comp.append((r["returned"] - r["ready"]) * 1.0e6)
        all_work.append((r["returned"] - r["sample"]) * 1.0e6)
    assert len(mutations) == (count if code == "M" else m["episodes"])
    costs = power(raw, start, m["end"])
    state = states(raw, start, m["end"])
    assert costs["energy_coverage"] >= 0.8 and costs["gpu_mw"] > 0
    r = dict(
        index=index,
        block=block,
        scene=scene,
        method=code,
        episodes=m["episodes"],
        frames=count,
        mutations=len(mutations),
        seconds=seconds,
        thermal=m["thermal"],
        late_1ms=sum(v > 1000 for v in late),
        late_period=sum(v > 1.0e6 / 120 for v in late),
        past_period=sum(v > 0 for v in ready),
        early_100us=sum(v < -100 for v in late),
        start_error_p99_us=quantile(late, 0.99),
        paint_cpu_ms=m["paint_cpu_s"] * 1.0e3,
        paint_gpu_ms=m["paint_gpu_s"] * 1.0e3,
        cpu_ms=m["cpu_s"] * 1.0e3,
        instructions=m["instructions"],
        process_mj=m["energy_nj"] * 1.0e-6,
        image_bytes=m["image_bytes"],
        cached_mib=m["cache_bytes"] / MIB,
        start_mib=m["start_bytes"] / MIB,
        end_mib=m["end_bytes"] / MIB,
        peak_mib=m["peak_bytes"] / MIB,
        mutation_ms=sum(mutations) * 1.0e-3,
        mutation_p99_us=quantile(mutations, 0.99),
        composition_ms=sum(comp) * 1.0e-3,
        composition_p99_us=quantile(comp, 0.99),
        path_ms=sum(all_work) * 1.0e-3,
        path_p99_us=quantile(all_work, 0.99),
        gpu_mj=costs["gpu_mw"] * seconds,
        gpu_on_pct=100 - state["gpu_off_pct"] if state else None,
        **costs,
    )
    return r, m["end"]


def tables(rows):
    summary = []
    changes = []
    for page in cost.PAGES:
        groups = {k: [r for r in rows if r["scene"] == page and r["method"] == k] for k in "MK"}
        for code, items in groups.items():
            assert [r["block"] for r in items] == list(range(1, 9))
            line = dict(scene=page, method=code, blocks=len(items))
            for key in items[0]:
                if key in line or key in ("index", "block"):
                    continue
                values = [r[key] for r in items]
                if key in ("episodes", "frames", "mutations", "image_bytes"):
                    assert len(set(values)) == 1
                agg = (
                    sum if key in ("late_1ms", "late_period", "past_period", "early_100us") else median
                )
                line[key] = agg(values) if None not in values else None
            summary.append(line)
        assert sum(a["index"] < b["index"] for a, b in zip(groups["M"], groups["K"])) == 4
        for key in METRICS:
            x = [r[key] for r in groups["M"]]
            y = [r[key] for r in groups["K"]]
            if None in x + y:
                continue
            delta = [b - a for a, b in zip(x, y)]
            changes.append(
                dict(
                    scene=page,
                    metric=key,
                    pairs=8,
                    lower=sum(d < 0 for d in delta),
                    higher=sum(d > 0 for d in delta),
                    median_delta=median(delta),
                    paired_pct=median(100 * d / a for d, a in zip(delta, x)) if min(x) > 0 else None,
                    **{f"delta_{i}": d for i, d in enumerate(delta, 1)},
                )
            )
    return {"trials.csv": rows, "summary.csv": summary, "changes.csv": changes}


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    info = json.loads((folder / "environment.json").read_text())
    checked_sources(info["source"], cost.FILES)
    assert info["order"] == [list(r) for r in cost.plan()]
    assert not info["meter_status"] and info["meter_sha256"] == cost.sha(folder / "energy.csv")
    tapes = {s: cost.stream(s) for s in cost.PAGES}
    assert info["inputs"] == {s: cost.digest(v[0]) for s, v in tapes.items()}
    assert info["images"] == cost.images(folder, tapes)
    raw = meter(folder)
    end = 0
    rows = []
    for i, (block, page, code) in enumerate(cost.plan(), 1):
        row, end = trial(folder, i, block, page, code, tapes, raw, end)
        rows.append(row)
    assert len(rows) == 48
    with TemporaryDirectory() as tmp:
        for name, table in tables(rows).items():
            out = Path(tmp) / name
            write_table(out, table)
            if write:
                (folder / name).write_bytes(out.read_bytes())
            else:
                assert (folder / name).read_bytes() == out.read_bytes(), name
    return dict(
        runs=len(rows),
        frames=sum(r["frames"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=cost.HERE / "cost")
    parser.add_argument("--write", action="store_true")
    a = parser.parse_args()
    print(json.dumps(verify(a.folder, a.write), sort_keys=True))
