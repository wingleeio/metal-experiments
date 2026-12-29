"""Rebuild six two-slot timing comparisons from Metal timestamps and power intervals."""

from __future__ import annotations
import argparse
from collections import Counter
import csv
import gzip
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.center import run
from surface.tile.rank import checked_sources
from surface.compact.report import meter, power, states, quantile, MIB, write_table

SUMS = {"late_period", "late_1ms", "past_period", "early_100us", "reuse_waits", "app_waits", "ca_waits"}
FIXED = {"frames", "app_draws", "static_storage_mib"}
METRICS = """frames cpu_ms cpu_us_per_frame instructions process_mj gpu_mw gpu_mj gpu_on_pct
    app_draws app_gpu_ms ca_gpu_ms gpu_ms gpu_us_per_frame gpu_p99_us app_gpu_p99_us ca_gpu_p99_us
    source_mib static_storage_mib start_mib end_mib peak_mib setup_cpu_ms paint_gpu_ms
    submit_ms layer_ms render_ms reuse_ms total_ms cpu_path_p99_us due_p99_us queue_p99_us
    producer_gap_p99_us late_p99_us reuse_p99_us elapsed_p99_us
    cpu_with_setup_ms gpu_with_paint_ms""".split()


def union(intervals):
    """Elapsed seconds under command timestamps, ignoring overlap and gaps."""
    total = 0.0
    right = None
    for start, end in sorted(intervals):
        assert math.isfinite(start) and math.isfinite(end) and end > start
        if right is None or start >= right:
            total += end - start
        elif end > right:
            total += end - right
        else:
            continue
        right = end
    return total


def trial(folder, index, block, arm, phase, tapes, raw, images, previous, *, phases=12):
    name = f"{arm}-{block}"
    m = json.loads((folder / (name + ".json")).read_text())
    assert (m["trial"], m["index"], m["block"], m["arm"], m["phase"]) == (
        name,
        index,
        block,
        arm,
        phase,
    )
    path = folder / (name + ".csv.gz")
    assert run.sha(path) == m["sha256"]
    with gzip.open(path, "rt") as f:
        calls = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    duration, stream = tapes[arm]
    count = len(stream)
    page = images[arm]
    assert count == len(calls) == m["count"] and m["last"] == page["last"]
    cache = arm not in ("A", "S")
    width = page.get("columns", 1531)
    assert (m["width"], m["bands"]) == (width, page.get("regions", 0))
    if cache:
        assert page["bytes"] == m["storage"]
    assert 0 <= m["thermal"] < 2 and not m["status"] and m["rate"] > 0
    anchor = m["ticks"] / m["rate"]
    cycles = anchor * 120 - phase / phases
    assert abs(cycles - round(cycles)) < 1.0e-5
    start = m["begin"]
    elapsed = m["end"] - start
    assert previous < min(start, anchor) <= max(start, anchor) < m["drained"] <= m["end"]
    assert m["end"] - anchor >= duration - 1.0e-5 and 0 < m["cpu_s"] < elapsed
    assert min(m["energy_nj"], m["instructions"], m["setup_cpu_s"]) > 0
    assert all(0 < m[k + "_bytes"] <= m["peak_bytes"] for k in ("source", "pre", "post"))
    assert m["storage"] >= 4 * width * (3074 if cache else 2 * 961)
    assert m["paint_gpu_s"] >= 0 and bool(m["paint_gpu_s"]) == cache
    last = start
    stages = "arrive begin encoded producer layer composition returned".split()
    app, ca, gpu, late, finish, queue, gap = [], [], [], [], [], [], []
    for i, (r, (due, q)) in enumerate(zip(calls, stream)):
        assert all(math.isfinite(v) for v in r.values())
        assert (r["i"], r["q16"]) == (i, q) and abs(r["due"] - due) < 1.0e-9
        ordered = [last, *[r[t] for t in stages], m["drained"]]
        assert ordered == sorted(ordered), (name, i)
        last = r["returned"]
        assert r["waited"] in (0, 1, 2, 3)
        if i < 2:
            assert not r["waited"]
        else:
            old = calls[i - 2]
            assert max(old["ca_end"], old["app_end"]) <= r["begin"]
        assert r["layer"] <= r["ca_start"] < r["ca_end"] <= m["drained"], (name, i, r)
        ca.append((r["ca_start"], r["ca_end"]))
        spans = [ca[-1]]
        if cache:
            assert (
                not r["app_start"] and not r["app_end"] and r["begin"] == r["encoded"] == r["producer"]
            )
            assert r["waited"] < 2
            # A lower bound on submission-to-start delay, as render may
            # return after GPU work has already started.
            queue.append(max(0, r["ca_start"] - r["composition"]))
        else:
            assert r["encoded"] <= r["app_start"] < r["app_end"] <= m["drained"]
            app.append((r["app_start"], r["app_end"]))
            spans.append(app[-1])
            queue.append(max(0, r["app_start"] - r["producer"]))
            gap.append(r["ca_start"] - r["app_end"])
        gpu.append(union(spans))
        late.append(r["arrive"] - anchor - due)
        finish.append(r["ca_end"] - anchor - due)
    assert len(app) == (0 if cache else count)
    costs = power(raw, start, m["end"])
    state = states(raw, start, m["end"])
    assert costs["energy_coverage"] >= 0.8 and costs["gpu_mw"] > 0
    gpu_ms = union(app + ca) * 1000
    app_ms = sum(b - a for a, b in app) * 1000
    ca_ms = sum(b - a for a, b in ca) * 1000
    assert 0 < gpu_ms <= app_ms + ca_ms + 0.000001
    assert gpu_ms <= sum(gpu) * 1000 + 0.000001

    def delta(a, b):
        return [r[b] - r[a] for r in calls]

    def total(a, b):
        return sum(delta(a, b)) * 1.0e3

    def tail(values):
        return quantile(values, 0.99) * 1.0e6 if values else None

    return dict(
        index=index,
        block=block,
        arm=arm,
        phase=phase,
        frames=count,
        seconds=elapsed,
        thermal=m["thermal"],
        late_period=sum(x > 1 / 120 for x in late),
        late_1ms=sum(x > 0.001 for x in late),
        past_period=sum(x > 1 / 120 for x in finish),
        early_100us=sum(x < -0.0001 for x in late),
        launch_late_us=(start - anchor) * 1.0e6,
        late_p99_us=tail(late),
        due_p99_us=tail(finish),
        reuse_waits=sum(bool(r["waited"]) for r in calls),
        app_waits=sum(bool(int(r["waited"]) & 2) for r in calls),
        ca_waits=sum(bool(int(r["waited"]) & 1) for r in calls),
        app_draws=len(app),
        app_gpu_ms=app_ms,
        ca_gpu_ms=ca_ms,
        gpu_ms=gpu_ms,
        overlap_ms=app_ms + ca_ms - gpu_ms,
        gpu_us_per_frame=gpu_ms * 1000 / count,
        app_gpu_p99_us=tail([b - a for a, b in app]),
        ca_gpu_p99_us=tail([b - a for a, b in ca]),
        gpu_p99_us=tail(gpu),
        queue_p99_us=tail(queue),
        producer_gap_p99_us=tail(gap),
        setup_cpu_ms=m["setup_cpu_s"] * 1000,
        paint_gpu_ms=m["paint_gpu_s"] * 1000,
        cpu_ms=m["cpu_s"] * 1000,
        cpu_us_per_frame=m["cpu_s"] * 1.0e6 / count,
        cpu_with_setup_ms=(m["cpu_s"] + m["setup_cpu_s"]) * 1.0e3,
        gpu_with_paint_ms=gpu_ms + m["paint_gpu_s"] * 1.0e3,
        instructions=m["instructions"],
        process_mj=m["energy_nj"] * 1.0e-6,
        static_storage_mib=m["storage"] / MIB,
        source_mib=m["source_bytes"] / MIB,
        start_mib=m["pre_bytes"] / MIB,
        end_mib=m["post_bytes"] / MIB,
        peak_mib=m["peak_bytes"] / MIB,
        submit_ms=total("begin", "producer"),
        layer_ms=total("producer", "layer"),
        render_ms=total("layer", "composition"),
        reuse_ms=total("arrive", "begin"),
        total_ms=total("arrive", "returned"),
        cpu_path_p99_us=tail(delta("begin", "returned")),
        reuse_p99_us=tail(delta("arrive", "begin")),
        elapsed_p99_us=tail(delta("arrive", "returned")),
        gpu_mj=costs["gpu_mw"] * elapsed,
        gpu_on_pct=100 - state["gpu_off_pct"] if state else None,
        **costs,
    ), m["end"]


def tables(rows, protocol=run):
    count = len(protocol.PHASES)
    width = len(protocol.ARMS)
    assert count == 2 * width
    assert [(r["block"], r["arm"], r["phase"]) for r in rows] == list(protocol.schedule())
    assert [r["index"] for r in rows] == list(range(1, count * width + 1))
    groups = {k: [r for r in rows if r["arm"] == k] for k in protocol.ARMS}
    summary, changes = [], []
    for k, items in groups.items():
        assert [r["block"] for r in items] == list(range(1, count + 1))
        assert tuple(r["phase"] for r in items) == protocol.PHASES
        assert Counter((r["index"] - 1) % width for r in items) == {i: 2 for i in range(width)}
        line = dict(arm=k, blocks=len(items))
        for key in items[0]:
            if key in line or key in ("phase", "index", "block"):
                continue
            values = [r[key] for r in items]
            if key in FIXED:
                assert len(set(values)) == 1
            assert None not in values or all(x is None for x in values) or key == "gpu_on_pct"
            line[key] = (sum if key in SUMS else median)(values) if None not in values else None
        summary.append(line)
    for ref, target in combinations(protocol.ARMS, 2):
        assert sum(a["index"] < b["index"] for a, b in zip(groups[ref], groups[target])) == width
        for key in METRICS:
            x, y = ([r[key] for r in groups[k]] for k in (ref, target))
            if None in x + y:
                continue
            delta = [b - a for a, b in zip(x, y)]
            changes.append(
                dict(
                    reference=ref,
                    target=target,
                    metric=key,
                    pairs=len(x),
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
        raise RuntimeError("Enable Python assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    checked_sources(meta["source"], run.FILES)
    assert meta["order"] == [list(r) for r in run.schedule()]
    assert not meta["meter_status"] and meta["meter_sha256"] == run.sha(folder / "energy.csv")
    tapes = run.inputs()
    assert meta["positions"] == {k: run.digest(run.encode(t)) for k, t in tapes.items()}
    images = run.verify_images(folder, tapes)
    assert meta["images"] == images
    assert images["B"]["bytes"] > images["C"]["bytes"] > images["D"]["bytes"]
    assert all(images[k]["bytes"] == images[j]["bytes"] for k, j in ("CE", "DF"))
    pixels = [
        dict(
            name=name,
            columns=m.get("columns", 1531),
            regions=m.get("regions", 0),
            **{
                k: m[k]
                for k in (
                    "count",
                    "integer",
                    "max_error",
                    "peak_px",
                    "max_pair_px",
                    "hash_differences",
                    "prior_difference",
                    "prior_spread",
                    "stuck",
                    "reverse",
                    "extra",
                )
            },
        )
        for name, m in images.items()
        if isinstance(m, dict)
    ]
    raw = meter(folder)
    end = 0
    rows = []
    for index, (block, arm, phase) in enumerate(run.schedule(), 1):
        row, end = trial(folder, index, block, arm, phase, tapes, raw, images, end)
        rows.append(row)
    out = tables(rows)
    out["pixels.csv"] = pixels
    with TemporaryDirectory() as d:
        for name, v in out.items():
            temp = Path(d) / name
            write_table(temp, v)
            if write:
                (folder / name).write_bytes(temp.read_bytes())
            else:
                assert (folder / name).read_bytes() == temp.read_bytes(), name
    return dict(
        processes=len(rows),
        frames=sum(r["frames"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
        checked=sum(r["count"] for r in pixels),
        integer_sweep=3072 * 2 * len(run.SWEEPS),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=run.HERE / "data")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    print(json.dumps(verify(args.folder, args.write), sort_keys=True))
