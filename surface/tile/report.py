"""Verify every measured submission and reproduce the two paired comparisons."""

from __future__ import annotations
import argparse
import json
import gzip
import csv
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.tile import rank, confirm
from surface.finish.cost import checks
from surface.compact import report as accounting
from surface.tile.search import PAGES, SCENES, HERE, encoded, sha, digest
from analyze import write_table

ARMS = "ABC"
METRICS = ["count", "seconds", "late_p99_ms", "from_due_p99_ms", "target_bytes", *accounting.METRICS]


def paired(rows, scene, reference, target):
    a = [r for r in rows if r["scene"] == scene and r["arm"] == reference]
    b = [r for r in rows if r["scene"] == scene and r["arm"] == target]
    assert [r["block"] for r in a] == [r["block"] for r in b] == list(range(1, 7))
    assert sum(r["index"] < q["index"] for r, q in zip(a, b)) == 3
    for metric in METRICS:
        left = [r[metric] for r in a]
        right = [r[metric] for r in b]
        if None in left + right or min(left) <= 0:
            continue
        delta = [y - x for x, y in zip(left, right)]
        rel = [100 * d / x for x, d in zip(left, delta)]
        yield dict(
            scene=scene,
            reference=reference,
            target=target,
            metric=metric,
            pairs=len(delta),
            lower=sum(d < 0 for d in delta),
            higher=sum(d > 0 for d in delta),
            median_change=median(delta),
            paired_pct=median(rel),
            **{f"pct_{i}": p for i, p in enumerate(rel, 1)},
        )


def tables(rows):
    sums = {"late_1ms", "late_period", "gpu_after_period", "waited"}
    summary = []
    relative = []
    for scene in PAGES:
        for arm in ARMS:
            group = [r for r in rows if r["scene"] == scene and r["arm"] == arm]
            line = dict(
                scene=scene, arm=arm, code=group[0]["code"], shape=group[0]["shape"], blocks=len(group)
            )
            for k in (
                "count",
                "waited",
                "late_1ms",
                "late_period",
                "gpu_after_period",
                "energy_coverage",
                *METRICS[1:],
            ):
                values = [r[k] for r in group]
                line[k] = None if None in values else (sum if k in sums else median)(values)
            for k in ("code", "shape", "count", "resource_bytes", "target_bytes", "table_bytes"):
                assert all(r[k] == line[k] for r in group)
            summary.append(line)
        for ref, trial in ("AB", "AC", "BC"):
            relative.extend(paired(rows, scene, ref, trial))
    return {"trials.csv": rows, "changes.csv": relative, "summary.csv": summary}


def verify_kit(folder, screen, info, pick, tapes):
    from surface.tile import package
    from surface.tile.search import ROOT

    plan = package.plan(screen)
    assert info["plan_sha256"] == digest(package.encode(plan))
    manifest = folder / "KIT.sha256"
    assert info["kit_sha256"] == sha(manifest)
    kit = {}
    for line in manifest.read_text().splitlines():
        h, path = line.split("  ", 1)
        assert path not in kit and len(bytes.fromhex(h)) == 32
        kit[path] = h
    assert kit["plan.json"] == info["plan_sha256"]
    assert kit["portable.py"] == sha(HERE / "portable.py") and kit["Check.command"] == sha(
        HERE / "Check.command"
    )
    assert {p: kit[p] for p in package.SOURCES} == info["source"]
    assert all(kit["inputs/" + k + ".txt"] == v for k, v in plan["tapes"].items())
    for f, h in info["source"].items():
        if not f.startswith("build/"):
            assert sha(ROOT / f) == h, f
    # Offscreen outputs can differ between operating systems. Check the
    # complete set, including equality with the independent local linear
    # path, then compare A against B on every offset on the second machine.
    seen = {}
    for logged, expected in zip(info["images"], plan["images"]):
        s, arm = logged["scene"], logged["arm"]
        assert {**logged, "sha256": expected["sha256"]} == expected
        if logged["sha256"] == expected["sha256"]:
            continue
        f = folder / (s + "-" + arm + ".images.csv.gz")
        raw = gzip.decompress(f.read_bytes())
        assert digest(raw) == logged["sha256"]
        rows = list(csv.DictReader(raw.decode("ascii").splitlines()))
        sequence = rank.positions(s)[1] if s == "edge" else tapes[s, arm][1]
        assert len(rows) == len(sequence) == logged["steps"]
        for i, (record, (_, q)) in enumerate(zip(rows, sequence)):
            assert int(record["i"]) == i and int(record["q16"]) == q
            assert int(record["bytes"]) == 4 * confirm.search_size(s)
            assert all(int(record[k + "_diff"]) == 0 for k in ("linear", "direct", "row"))
            assert len(bytes.fromhex(record["sha256"])) == 32
            assert seen.setdefault((s, q), record["sha256"]) == record["sha256"]
    by_position = {(r["scene"], r["arm"]): r["sha256"] for r in info["images"]}
    assert all(by_position[s, "A"] == by_position[s, "B"] for s in SCENES)


def verify(folder=HERE / "data", screen=HERE / "screen", write=False):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    pick = rank.verify(screen)
    info = json.loads((folder / "environment.json").read_text())
    assert not info["meter_status"] and info["meter_sha256"] == sha(folder / "energy.csv")
    assert info["pick"] == pick and info["schedule"] == [list(spec) for spec in confirm.plan()]
    tapes = confirm.sequences()
    assert len(info["images"]) == 8
    if "kit_sha256" in info:
        verify_kit(folder, screen, info, pick, tapes)
    else:
        rank.checked_sources(info["source"], confirm.FILES)
        assert info["positions"] == checks(tapes)
        assert info["images"] == list(confirm.images(tapes, pick, False))
        assert info["samples"] == {s: digest(encoded(s)) for s in SCENES}
    samples = accounting.meter(folder)
    rows = []
    end = 0
    for i, (block, scene, arm) in enumerate(confirm.plan(), 1):
        trial = confirm.name(block, scene, arm)
        code, shape = confirm.variant(pick, arm)
        m = json.loads((folder / (trial + ".json")).read_text())
        assert m["arm"] == arm and m["shape"] == shape
        work = accounting.trial(
            folder, i, (block, scene, code), samples, end, name=trial, schedule=tapes[scene, arm]
        )
        work.update(arm=arm, shape=shape)
        if arm != "A":
            assert work["table_bytes"] == pick[scene + "_bytes"]
        rows.append(work)
        end = m["end"]
    assert len(rows) == 36
    with TemporaryDirectory() as d:
        for f, data in tables(rows).items():
            path = Path(d) / f
            write_table(path, data)
            if write:
                (folder / f).write_bytes(path.read_bytes())
            else:
                assert path.read_bytes() == (folder / f).read_bytes(), f
    return dict(
        runs=len(rows),
        submissions=sum(r["count"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
        images=sum(r["steps"] for r in info["images"]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    p.add_argument("--screen", type=Path, default=HERE / "screen")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    print(json.dumps(verify(a.folder, a.screen, a.write), sort_keys=True))
