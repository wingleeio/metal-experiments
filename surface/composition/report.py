"""Rebuild all cost, phase and image comparisons from the serial offscreen test."""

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
from surface.composition import run
from surface.tile.rank import checked_sources
from surface.compact.report import meter, power, states, quantile, MIB, write_table
from lab.score import displacement

METRICS = """frames cpu_ms cpu_us_per_frame instructions process_mj gpu_mw gpu_mj gpu_on_pct
            app_draws app_gpu_ms app_gpu_p99_us source_mib static_storage_mib
            start_mib end_mib peak_mib setup_cpu_ms submit_ms handoff_ms
            layer_ms render_ms drain_ms total_ms serial_p99_us cpu_path_p99_us due_p99_us
            host_p99_us""".split()


def comparison(folder):
    result = []
    for left, right in ("AB", "CD"):
        a, b = (run.read(folder / (k + ".images.csv")) for k in (left, right))
        assert len(a) == len(b)
        changed = missing = extra = reverse = 0
        same = intpos = 0
        greatest = 0.0
        for i, (p, q) in enumerate(zip(a, b)):
            pos = int(p["q16"])
            assert int(q["q16"]) == pos
            intpos += pos % 65536 == 0
            same += p["sha256"] == q["sha256"]
            a0 = int(p["numerator"]) / int(p["denominator"])
            b0 = int(q["numerator"]) / int(q["denominator"])
            greatest = max(greatest, abs(a0 - b0))
            if not i:
                continue
            l = a[i - 1]["sha256"] != p["sha256"]
            r = b[i - 1]["sha256"] != q["sha256"]
            if pos != int(a[i - 1]["q16"]):
                changed += 1
                missing += l and not r
                before = int(b[i - 1]["q16"]) // 65536 + int(b[i - 1]["numerator"]) / int(
                    b[i - 1]["denominator"]
                )
                target = displacement(pos / 65536.0, int(b[i - 1]["q16"]) / 65536.0)
                actual = displacement(pos // 65536 + b0, before)
                reverse += target * actual < 0 and abs(actual) > 0.004
            elif r and not l:
                extra += 1
        result.append(
            dict(
                control=left,
                cache=right,
                frames=len(a),
                integer=intpos,
                identical=same,
                max_projection_difference_px=greatest,
                new_offsets=changed,
                extra_repeats_at_new_offsets=missing,
                additional_changes_at_same_offset=extra,
                reversed_over_004=reverse,
            )
        )
    return result


def trial(folder, index, block, arm, phase, tapes, raw, images, previous, *, bands=False):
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
    assert run.sha(path) == m["sha256"] and m["begin"] > previous
    with gzip.open(path, "rt") as f:
        calls = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    duration, stream = tapes[arm]
    count = len(stream)
    assert count == len(calls) == m["count"] and m["last"] == images[arm]["last"]
    cache = arm in ("BCD" if bands else "BD")
    width = 1531
    if bands:
        if cache:
            page = images[arm]
            width = page["columns"]
            assert (m["width"], m["bands"], m["storage"]) == (width, page["regions"], page["bytes"])
        else:
            assert m["width"] == width and not m["bands"]
    assert 0 <= m["thermal"] < 2 and not m["status"] and m["rate"] > 0
    anchor = m["ticks"] / m["rate"]
    cycles = anchor * 120 - phase / 8
    assert abs(cycles - round(cycles)) < 1.0e-5
    start = m["begin"]
    elapsed = m["end"] - start
    assert previous < anchor < m["drained"] <= m["end"] and start < m["drained"]
    assert m["end"] - anchor >= duration - 1.0e-5 and 0 < m["cpu_s"] < elapsed
    assert min(m["energy_nj"], m["instructions"], m["setup_cpu_s"]) > 0
    assert all(0 < m[k + "_bytes"] <= m["peak_bytes"] for k in ("source", "pre", "post"))
    assert m["storage"] >= 4 * width * (3074 if cache else 2 * 961)
    assert m["paint_gpu_s"] >= 0 and bool(m["paint_gpu_s"]) == cache
    last = start
    stages = ("begin", "encoded", "producer", "ready", "layer", "composition", "fence")
    app = []
    late = []
    finish = []
    for i, (r, (due, q)) in enumerate(zip(calls, stream)):
        assert all(math.isfinite(v) for v in r.values())
        assert (r["i"], r["q16"]) == (i, q) and abs(r["due"] - due) < 1.0e-9
        ordered = [last, *[r[t] for t in stages], m["drained"]]
        assert ordered == sorted(ordered)
        last = r["fence"]
        if cache:
            assert not r["gpu_start"] and not r["gpu_end"] and r["begin"] == r["ready"]
        else:
            assert start <= r["gpu_start"] < r["gpu_end"] <= m["drained"]
            app.append(1.0e6 * (r["gpu_end"] - r["gpu_start"]))
        late.append(1.0e6 * (r["begin"] - anchor - due))
        finish.append(1.0e6 * (r["fence"] - anchor - due))
    assert len(app) == (0 if cache else count)
    costs = power(raw, start, m["end"])
    state = states(raw, start, m["end"])
    assert costs["energy_coverage"] >= 0.8 and costs["gpu_mw"] > 0

    def spans(a, b):
        return [(r[b] - r[a]) * 1.0e6 for r in calls]

    def total(a, b):
        return sum(spans(a, b)) / 1.0e3

    def p99(a, b):
        return quantile(spans(a, b), 0.99)

    issue = spans("begin", "producer")
    host = spans("ready", "composition")
    return dict(
        index=index,
        block=block,
        arm=arm,
        phase=phase,
        frames=count,
        seconds=elapsed,
        thermal=m["thermal"],
        late_period=sum(x > 1.0e6 / 120 for x in late),
        late_1ms=sum(x > 1000 for x in late),
        past_period=sum(x > 1.0e6 / 120 for x in finish),
        early_100us=sum(x < -100 for x in late),
        launch_late_us=(start - anchor) * 1.0e6,
        late_p99_us=quantile(late, 0.99),
        due_p99_us=quantile(finish, 0.99),
        app_draws=len(app),
        app_gpu_ms=sum(app) / 1000,
        app_gpu_p99_us=quantile(app, 0.99) if app else None,
        setup_cpu_ms=m["setup_cpu_s"] * 1000,
        paint_gpu_ms=m["paint_gpu_s"] * 1.0e3,
        cpu_ms=m["cpu_s"] * 1000,
        cpu_us_per_frame=m["cpu_s"] * 1.0e6 / count,
        instructions=m["instructions"],
        process_mj=m["energy_nj"] * 1.0e-6,
        static_storage_mib=m["storage"] / MIB,
        source_mib=m["source_bytes"] / MIB,
        start_mib=m["pre_bytes"] / MIB,
        end_mib=m["post_bytes"] / MIB,
        peak_mib=m["peak_bytes"] / MIB,
        submit_ms=sum(issue) / 1.0e3,
        handoff_ms=total("producer", "ready"),
        layer_ms=total("ready", "layer"),
        render_ms=total("layer", "composition"),
        drain_ms=total("composition", "fence"),
        total_ms=total("begin", "fence"),
        serial_p99_us=p99("begin", "fence"),
        cpu_path_p99_us=quantile([x + y for x, y in zip(issue, host)], 0.99),
        host_p99_us=p99("ready", "composition"),
        gpu_mj=costs["gpu_mw"] * elapsed,
        gpu_on_pct=100 - state["gpu_off_pct"] if state else None,
        **costs,
    ), m["end"]


def tables(rows, pairs=("AB", "CD", "BD", "AD", "AC")):
    summary = []
    changes = []
    groups = {k: [r for r in rows if r["arm"] == k] for k in "ABCD"}
    for code, items in groups.items():
        assert [r["block"] for r in items] == list(range(1, 9))
        assert tuple(r["phase"] for r in items) == run.PHASES
        line = dict(arm=code, blocks=len(items))
        for key in items[0]:
            if key in line or key in ("phase", "index", "block"):
                continue
            values = [r[key] for r in items]
            if key in ("frames", "app_draws", "static_storage_mib"):
                assert len(set(values)) == 1
            agg = sum if key in ("late_1ms", "late_period", "past_period", "early_100us") else median
            line[key] = agg(values) if None not in values else None
        summary.append(line)
    for ref, target in pairs:
        assert sum(a["index"] < b["index"] for a, b in zip(groups[ref], groups[target])) == 4
        for key in METRICS:
            x = [r[key] for r in groups[ref]]
            y = [r[key] for r in groups[target]]
            if None in x + y:
                continue
            delta = [b - a for a, b in zip(x, y)]
            changes.append(
                dict(
                    reference=ref,
                    target=target,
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
    checked_sources(info["source"], run.FILES)
    assert info["order"] == [list(r) for r in run.schedule()]
    assert not info["meter_status"] and info["meter_sha256"] == run.sha(folder / "energy.csv")
    tapes = run.inputs()
    assert info["positions"] == {s: run.digest(run.encode(t)) for s, t in tapes.items()}
    assert info["images"] == run.verify_images(folder, tapes)
    raw = meter(folder)
    end = 0
    rows = []
    for i, (block, arm, phase) in enumerate(run.schedule(), 1):
        r, end = trial(folder, i, block, arm, phase, tapes, raw, info["images"], end)
        rows.append(r)
    assert len(rows) == 32
    with TemporaryDirectory() as d:
        for name, values in {**tables(rows), "pixels.csv": comparison(folder)}.items():
            out = Path(d) / name
            write_table(out, values)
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
    parser.add_argument("folder", nargs="?", type=Path, default=run.HERE / "data")
    parser.add_argument("--write", action="store_true")
    a = parser.parse_args()
    print(json.dumps(verify(a.folder, a.write), sort_keys=True))
