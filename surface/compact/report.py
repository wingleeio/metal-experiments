"""Audit exact pixels, per-submission times and complete energy intervals offline."""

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
from surface.compact.run import (
    INPUTS,
    CASES,
    SIZES,
    HERE,
    ROOT,
    plan,
    positions,
    encoded,
    digest,
    check_images,
)
from work import meter, power, states, sha, write_table
from analyze import quantile

NAMES = {"M": "smooth", "L": "linear", "S": "short index", "D": "direct ops"}
MIB = 1024**2
METRICS = """cpu_ms gpu_ms setup_cpu_ms encode_p99_us gpu_p99_us submit_p99_us late_p99_ms from_due_p99_ms
resource_bytes table_bytes start_mib end_mib peak_mib process_mj gpu_mw gpu_mj gpu_on_pct""".split()


def trial(folder, index, key, samples, previous=0, *, name=None, schedule=None):
    block, scene, code = key
    name = name or f"{scene}-{code}-{block}"
    m = json.loads((folder / (name + ".json")).read_text())
    assert (m["block"], m["scene"], m["code"]) == key and m["index"] == index and m["trial"] == name
    assert not m["status"] and 0 <= m["thermal"] < 2
    assert (m["width"], m["height"]) == SIZES[scene]
    data = folder / (name + ".csv.gz")
    assert sha(data) == m["sha256"]
    with gzip.open(data, "rt") as stream:
        rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(stream)]
    duration, sequence = positions(scene) if schedule is None else schedule
    assert len(rows) == m["count"] == len(sequence)
    start = m["begin"]
    assert previous < start < m["drained"] <= m["end"]
    elapsed = m["end"] - start
    assert elapsed >= duration - 0.00001
    assert 0 < m["cpu_s"] < elapsed and m["setup_cpu_s"] > 0 and m["energy_nj"] > 0
    assert 0 < m["start_bytes"] <= m["peak_bytes"] and 0 < m["end_bytes"] <= m["peak_bytes"]
    assert (
        0 < m["table_bytes"] <= m["resource_bytes"]
        and m["target_bytes"] >= 8 * m["width"] * m["height"]
    )
    seen = {}
    last = start
    for i, (r, (due, q)) in enumerate(zip(rows, sequence)):
        assert all(math.isfinite(v) for v in r.values())
        assert r["i"] == i and r["q16"] == q and abs(r["due"] - due) < 1e-9
        assert r["slot"] in (0, 1) and r["waited"] in (0, 1)
        assert last <= r["begin"] <= r["encoded"] <= r["returned"] <= m["drained"]
        assert r["begin"] >= seen.get(r["slot"], start)
        assert start <= r["gpu_start"] < r["gpu_end"] <= m["drained"]
        assert r["begin"] <= r["feedback"] <= m["drained"]
        seen[r["slot"]] = r["feedback"]
        last = r["returned"]
    timings = [(r["gpu_end"] - r["gpu_start"]) * 1e6 for r in rows]
    cost = power(samples, start, m["end"])
    residency = states(samples, start, m["end"])
    assert cost["energy_coverage"] >= 0.8 and cost["gpu_mw"] > 0

    def us(a, b):
        return quantile([(r[b] - r[a]) * 1e6 for r in rows], 0.99)

    late = [(r["begin"] - start - r["due"]) * 1000 for r in rows]
    ready = [(r["gpu_end"] - start - r["due"]) * 1000 for r in rows]
    return dict(
        index=index,
        block=block,
        trial=name,
        scene=scene,
        code=code,
        path=NAMES.get(code, code),
        count=len(rows),
        seconds=elapsed,
        thermal=m["thermal"],
        waited=sum(int(r["waited"]) for r in rows),
        late_1ms=sum(t > 1 for t in late),
        late_period=sum(t > 1000 / 120 for t in late),
        gpu_after_period=sum(t > 1000 / 120 for t in ready),
        late_p99_ms=quantile(late, 0.99),
        from_due_p99_ms=quantile(ready, 0.99),
        cpu_ms=m["cpu_s"] * 1e3,
        setup_cpu_ms=m["setup_cpu_s"] * 1e3,
        gpu_ms=sum(timings) * 0.001,
        gpu_p99_us=quantile(timings, 0.99),
        encode_p99_us=us("begin", "encoded"),
        submit_p99_us=us("begin", "returned"),
        resource_bytes=m["resource_bytes"],
        table_bytes=m["table_bytes"],
        target_bytes=m["target_bytes"],
        start_mib=m["start_bytes"] / MIB,
        end_mib=m["end_bytes"] / MIB,
        peak_mib=m["peak_bytes"] / MIB,
        process_mj=m["energy_nj"] / 1e6,
        gpu_mj=cost["gpu_mw"] * elapsed,
        gpu_on_pct=100 - residency["gpu_off_pct"] if residency else None,
        **cost,
    )


def changes(rows):
    match = {(r["scene"], r["block"], r["code"]): r for r in rows}
    assert len(match) == len(rows)
    for scene in CASES:
        for baseline in ("M", "L"):
            for code in NAMES:
                if code == baseline:
                    continue
                refs = [match[scene, i, baseline] for i in range(1, 5)]
                tests = [match[scene, i, code] for i in range(1, 5)]
                for metric in METRICS:
                    if any(r[metric] is None for r in refs + tests):
                        continue
                    deltas = [t[metric] - r[metric] for t, r in zip(tests, refs)]
                    assert all(r[metric] > 0 for r in refs)
                    yield dict(
                        scene=scene,
                        baseline=baseline,
                        code=code,
                        metric=metric,
                        pairs=len(deltas),
                        lower=sum(x < 0 for x in deltas),
                        higher=sum(x > 0 for x in deltas),
                        median_delta=median(deltas),
                        median_change_pct=median(100 * x / r[metric] for x, r in zip(deltas, refs)),
                        **{"delta_" + str(i): v for i, v in enumerate(deltas, 1)},
                    )


def summarize(rows):
    totals = {"count", "waited", "late_1ms", "late_period", "gpu_after_period"}
    for scene in CASES:
        for code in NAMES:
            group = [r for r in rows if r["scene"] == scene and r["code"] == code]
            assert [r["block"] for r in group] == [1, 2, 3, 4]
            for field in ("resource_bytes", "target_bytes", "table_bytes"):
                assert len({r[field] for r in group}) == 1
            summary = dict(scene=scene, code=code, path=NAMES[code], blocks=len(group))
            for k in group[0]:
                if k in ("index", "trial", "block") or k in summary:
                    continue
                values = [r[k] for r in group]
                summary[k] = None if None in values else (sum if k in totals else median)(values)
            yield summary


def identical(folder):
    # Do not assume a repeated shader position reached the screen or was
    # known to be on screen when the next submission began.
    for scene, (base, n, _, _) in CASES.items():
        with gzip.open(ROOT / base / "extended-01.csv.gz", "rt") as log:
            frames = [r for r in csv.DictReader(log) if int(r["measured"]) and float(r["commit"])]
        with (folder / (scene + ".images.csv")).open() as stream:
            images = list(csv.DictReader(stream))
        assert len(frames) == len(images) == n
        same = [i for i in range(1, n) if images[i - 1]["sha256"] == images[i]["sha256"]]
        shown = [i for i in same if float(frames[i - 1]["actual"]) > 0]
        yield dict(
            scene=scene,
            submissions=n,
            unique_uniforms=len({r["q16"] for r in images}),
            unique_images=len({r["sha256"] for r in images}),
            adjacent_same_image=len(same),
            adjacent_same_different_uniform=sum(images[i - 1]["q16"] != images[i]["q16"] for i in same),
            preceding_zero=len(same) - len(shown),
            positive_by_sample=sum(
                float(frames[i - 1]["actual"]) <= float(frames[i]["sampled"]) for i in shown
            ),
            zero_then_positive=sum(i not in shown and float(frames[i]["actual"]) > 0 for i in same),
        )


def reconstruct(folder):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    env = json.loads((folder / "environment.json").read_text())
    assert list(plan()) == [tuple(t) for t in env["schedule"]]
    assert set(env["sources"]) == set(INPUTS)
    for p, checksum in env["sources"].items():
        if p.startswith("build/"):
            assert len(bytes.fromhex(checksum)) == 32
        else:
            assert sha(ROOT / p) == checksum, p
    assert not env["meter_status"] and env["meter_sha256"] == sha(folder / "energy.csv")
    assert env["positions"] == {s: digest(encoded(s)) for s in SIZES}
    assert env["images"] == {s: check_images(s, folder / (s + ".images.csv")) for s in SIZES}
    samples = meter(folder)
    assert all(t["start"] < t["end"] for t in samples)
    assert all(a["end"] == b["start"] for a, b in zip(samples, samples[1:]))
    end = 0
    rows = []
    for i, key in enumerate(plan(), 1):
        row = trial(folder, i, key, samples, end)
        rows.append(row)
        end = json.loads((folder / (row["trial"] + ".json")).read_text())["end"]
    assert {p.stem for p in folder.glob("*-*.json")} == {r["trial"] for r in rows}
    assert {p.name[:-7] for p in folder.glob("*.csv.gz")} == {r["trial"] for r in rows}
    return {
        "identical.csv": list(identical(folder)),
        "summary.csv": list(summarize(rows)),
        "paired.csv": list(changes(rows)),
        "trials.csv": rows,
    }


def verify(folder, write=False):
    results = reconstruct(folder)
    with TemporaryDirectory() as t:
        for file, rows in results.items():
            path = Path(t) / file
            write_table(path, rows)
            if write:
                (folder / file).write_bytes(path.read_bytes())
            else:
                assert (folder / file).read_bytes() == path.read_bytes(), file
    rows = results["trials.csv"]
    return dict(
        processes=len(rows),
        submissions=sum(t["count"] for t in rows),
        pressure=sum(t["waited"] for t in rows),
        checked_bytes=sum(3 * 4 * w * h * len(positions(s)[1]) for s, (w, h) in SIZES.items()),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    p.add_argument("--write", action="store_true", help="Regenerate summary files after a local run")
    a = p.parse_args()
    print(json.dumps(verify(a.folder, a.write), sort_keys=True))
