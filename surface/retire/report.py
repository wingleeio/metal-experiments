"""Audit slot safety, images, process costs and hardware counter intervals."""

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
from surface.retire import run
from surface.tile.rank import checked_sources
from surface.compact.inputs import SIZES
from surface.compact.report import meter, power, states, quantile, MIB, write_table

METRICS = """cpu_ms process_mj instructions cycles irq_wakes idle_wakes begin_p99_us submit_p99_us path_p99_us
            call_p99_us sample_p99_us delay_median_us delay_p99_us start_mib end_mib peak_mib
            gpu_mw gpu_mj gpu_on_pct dispatch_ms dispatch_median_us dispatch_p99_us""".split()


def inspect(meta, calls, tape, refs):
    method, counters = run.CONFIG[meta["code"]]
    assert (meta["method"], meta["counters"]) == (method, counters)
    assert not meta["status"] and 0 <= meta["thermal"] < 2
    assert (meta["width"], meta["height"]) == SIZES[meta["scene"]]
    n = meta["count"]
    assert n == len(calls) == len(tape[1]) == len(refs)
    event = method == "E"
    assert meta["serial"] == (n + 16 if event else 0)
    begin = meta["begin"]
    assert begin < meta["drained"] <= meta["end"]
    assert meta["end"] - begin >= tape[0] - 1.0e-5
    assert 0 < meta["cpu_s"] < meta["end"] - begin and meta["setup_cpu_s"] > 0
    assert (
        meta["heap_hz"] > 0
        and meta["energy_nj"] > 0
        and meta["instructions"] > 0
        and meta["cycles"] > 0
    )
    assert 0 < meta["start_bytes"] <= meta["peak_bytes"] and 0 < meta["end_bytes"] <= meta["peak_bytes"]
    assert meta["resource_bytes"] > 0 and meta["target_bytes"] >= 8 * meta["width"] * meta["height"]
    last = begin
    serials = [15, 16]
    freed = [begin, begin]
    observed = 16
    heap = []
    durations = []
    wait_count = 0
    for i, (r, (due, q)) in enumerate(zip(calls, tape[1])):
        assert all(math.isfinite(v) for v in r.values())
        assert r["i"] == i and r["q16"] == q and abs(r["due"] - due) < 1.0e-9
        assert r["slot"] in (0, 1) and r["waited"] in (0, 1)
        k = int(r["slot"])
        assert last <= r["request"] <= r["begin"] <= r["encoded"] <= r["returned"] <= meta["drained"]
        last = r["returned"]
        if event:
            assert r["feedback"] == r["gpu_start"] == r["gpu_end"] == 0
            assert observed <= r["observed"] <= i + 16
            observed = r["observed"]
            available = [j for j, t in enumerate(serials) if t <= observed]
            assert r["waited"] == int(not available)
            assert k == (available[0] if available else 0)
            serials[k] = 17 + i
        else:
            assert r["observed"] == 0
            assert freed[k] <= r["begin"] <= r["feedback"] <= meta["drained"]
            freed[k] = r["feedback"]
            assert begin <= r["gpu_start"] < r["gpu_end"] <= meta["drained"]
            durations.append((r["gpu_end"] - r["gpu_start"]) * 1.0e6)
        wait_count += int(r["waited"])
        if counters:
            assert 0 < r["tick0"] < r["tick1"]
            heap.append((r["tick1"] - r["tick0"]) * 1.0e6 / meta["heap_hz"])
        else:
            assert not r["tick0"] and not r["tick1"]
    run.verify_endpoints(meta, calls, refs)

    def p99(left, right):
        return quantile([(r[right] - r[left]) * 1.0e6 for r in calls], 0.99)

    delay = [(r["request"] - begin - r["due"]) * 1.0e6 for r in calls]
    return dict(
        index=meta["index"],
        block=meta["block"],
        scene=meta["scene"],
        code=meta["code"],
        method=method,
        counters=counters,
        count=n,
        seconds=meta["end"] - begin,
        thermal=meta["thermal"],
        conflicts=wait_count,
        late_1ms=sum(v > 1000 for v in delay),
        late_period=sum(v > 1.0e6 / 120 for v in delay),
        early_100us=sum(v < -100 for v in delay),
        delay_median_us=median(delay),
        delay_p99_us=quantile(delay, 0.99),
        cpu_ms=1000 * meta["cpu_s"],
        process_mj=meta["energy_nj"] * 1.0e-6,
        instructions=meta["instructions"],
        cycles=meta["cycles"],
        irq_wakes=meta["irq_wakes"],
        idle_wakes=meta["idle_wakes"],
        begin_p99_us=p99("request", "begin"),
        submit_p99_us=p99("begin", "returned"),
        path_p99_us=p99("request", "returned"),
        call_p99_us=p99("encoded", "returned"),
        sample_p99_us=p99("begin", "encoded"),
        target_bytes=meta["target_bytes"],
        resource_bytes=meta["resource_bytes"],
        start_mib=meta["start_bytes"] / MIB,
        end_mib=meta["end_bytes"] / MIB,
        peak_mib=meta["peak_bytes"] / MIB,
        gpu_feedback_ms=sum(durations) / 1000 if durations else None,
        gpu_feedback_p99_us=quantile(durations, 0.99) if durations else None,
        dispatch_ms=sum(heap) / 1000 if heap else None,
        dispatch_median_us=median(heap) if heap else None,
        dispatch_p99_us=quantile(heap, 0.99) if heap else None,
    )


def trial(folder, index, block, scene, code, tapes, refs, raw, previous):
    name = f"{scene}-{code}-{block}"
    m = json.loads((folder / (name + ".json")).read_text())
    assert (m["trial"], m["index"], m["block"], m["scene"], m["code"]) == (
        name,
        index,
        block,
        scene,
        code,
    )
    path = folder / (name + ".csv.gz")
    assert run.sha(path) == m["sha256"] and m["begin"] > previous
    with gzip.open(path, "rt") as f:
        calls = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    row = inspect(m, calls, tapes[scene], refs[scene])
    costs = power(raw, m["begin"], m["end"])
    state = states(raw, m["begin"], m["end"])
    assert costs["energy_coverage"] >= 0.8 and costs["gpu_mw"] > 0
    row.update(
        gpu_mj=costs["gpu_mw"] * row["seconds"],
        gpu_on_pct=100 - state["gpu_off_pct"] if state else None,
        **costs,
    )
    return row, m["end"]


def tables(rows):
    summary = []
    changes = []
    for scene in run.PAGES:
        groups = {
            key: [r for r in rows if r["scene"] == scene and r["code"] == key] for key in run.CONFIG
        }
        for key, group in groups.items():
            assert [r["block"] for r in group] == list(range(1, 9))
            line = dict(
                scene=scene,
                code=key,
                method=group[0]["method"],
                counters=group[0]["counters"],
                blocks=len(group),
            )
            for field in group[0]:
                if field in line or field in ("index", "block"):
                    continue
                v = [r[field] for r in group]
                if field in ("count", "target_bytes", "resource_bytes"):
                    assert len(set(v)) == 1
                agg = (
                    sum if field in ("conflicts", "late_period", "late_1ms", "early_100us") else median
                )
                line[field] = agg(v) if None not in v else None
            summary.append(line)
        for ref, other in ("AB", "CD", "AC", "BD"):
            assert sum(a["index"] < b["index"] for a, b in zip(groups[ref], groups[other])) == 4
            for key in METRICS:
                x = [r[key] for r in groups[ref]]
                y = [r[key] for r in groups[other]]
                if None in x + y:
                    continue
                delta = [b - a for a, b in zip(x, y)]
                changes.append(
                    dict(
                        scene=scene,
                        reference=ref,
                        candidate=other,
                        metric=key,
                        pairs=8,
                        lower=sum(d < 0 for d in delta),
                        higher=sum(d > 0 for d in delta),
                        median_delta=median(delta),
                        paired_pct=median(100 * d / a for d, a in zip(delta, x))
                        if min(x) > 0
                        else None,
                        **{f"delta_{i}": d for i, d in enumerate(delta, 1)},
                    )
                )
    return {"summary.csv": summary, "changes.csv": changes, "trials.csv": rows}


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    info = json.loads((folder / "environment.json").read_text())
    checked_sources(info["source"], run.FILES)
    assert info["config"] == {k: list(v) for k, v in run.CONFIG.items()}
    assert info["order"] == [list(v) for v in run.plan()]
    assert not info["meter_status"] and info["meter_sha256"] == run.sha(folder / "energy.csv")
    tapes = run.schedules()
    assert info["positions"] == {scene: run.digest(run.encode(t)) for scene, t in tapes.items()}
    assert info["images"] == run.verify_images(folder, tapes)
    refs = {s: run.references(s, t) for s, t in tapes.items()}
    raw = meter(folder)
    rows = []
    end = 0
    for i, (block, scene, code) in enumerate(run.plan(), 1):
        row, end = trial(folder, i, block, scene, code, tapes, refs, raw, end)
        rows.append(row)
    assert len(rows) == 64
    with TemporaryDirectory() as d:
        for name, table in tables(rows).items():
            out = Path(d) / name
            write_table(out, table)
            if write:
                (folder / name).write_bytes(out.read_bytes())
            else:
                assert (folder / name).read_bytes() == out.read_bytes(), name
    return dict(
        runs=len(rows),
        submissions=sum(r["count"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=run.HERE / "data")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    print(json.dumps(verify(a.folder, a.write), sort_keys=True))
