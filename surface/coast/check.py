"""Reproduce or audit one-transaction, full-size motion in an offscreen layer tree."""

from __future__ import annotations
import argparse
import csv
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.coast import capture
from surface.coast.capture import HERE, ROOT, SCENES, UNIT, displacement, write_table
from surface.finish.replay import sha

BIN = ROOT / "build/coast-images"


def rows_for(index, curve):
    n = 2 * (len(curve) - 1)
    for code in "MK":
        for step in range(n + 3):
            k = min(step // 2, len(curve) - 1)
            y = curve[k]
            if step < n and step % 2:
                y = (y + curve[k + 1]) / 2
            yield code, step, y
    yield "I", 0, curve[0]
    yield "I", 1, 377.0
    yield "I", n + 2, 377.0


def read_scene(path, scene, group):
    w, h, _ = SCENES[scene]
    size = w * h * 4
    with path.open() as file:
        reader = csv.DictReader(file)
        data = []
        for curve, index in group.items():
            by = {}
            for kind, t, y in rows_for(index, curve):
                r = next(reader)
                assert (int(r["case"]), r["mode"], int(r["index"])) == (index, kind, t)
                q = int(r["q16"])
                assert (
                    int(r["bytes"]) == size
                    and 0 <= q < 3072 * UNIT
                    and abs(displacement(y, q / UNIT)) <= 0.501 / UNIT
                )
                assert len(bytes.fromhex(r["sha256"])) == 32
                num = int(r["numerator"])
                den = int(r["denominator"])
                highest = int(r["max_error"])
                assert 0 <= int(r["different"]) <= size and 0 <= highest <= 255 and den > 0
                assert bool(highest) == bool(int(r["different"]))
                e = num / den - (q % UNIT) / UNIT
                assert math.isfinite(e)
                update = float(r["mutation_us"])
                assert math.isfinite(update) and update >= 0
                if kind == "K" and t or kind == "I" and t > 1:
                    assert update == 0
                by.setdefault(kind, []).append((y + e, e, highest, q, update, r["sha256"]))
            for kind, records in by.items():
                direct = by["M"]
                errors = [abs(z[1]) for z in records]
                identical = None
                reversals = None
                repeats = None
                if kind == "K":
                    identical = sum(a[5] == b[5] for a, b in zip(records, direct))
                if kind != "I":
                    direction = 1 if curve[-1] > curve[0] else -1
                    edges = list(zip(records[:-2], records[1:-2]))
                    reversals = sum((b[0] - a[0]) * direction < -1.0e-5 for a, b in edges)
                    repeats = sum(a[5] == b[5] for a, b in edges)
                data.append(
                    dict(
                        scene=scene,
                        case=index,
                        mode=kind,
                        images=len(records),
                        integer=sum(r[3] % UNIT == 0 for r in records),
                        bad_integer=sum(r[3] % UNIT == 0 and r[2] != 0 for r in records),
                        max_byte=max(r[2] for r in records),
                        over_one=sum(r[2] > 1 for r in records),
                        worst_px=max(errors),
                        over_004=sum(e > 0.004 for e in errors),
                        max_end_px=max(errors[-2:]),
                        reversals=reversals,
                        repeats=repeats,
                        same_as_manual=identical,
                        motion_cost_us=sum(r[4] for j, r in enumerate(records[:-2]) if not j % 2)
                        if kind != "I"
                        else None,
                        install_us=records[0][4],
                    )
                )
        assert next(reader, None) is None
    return data


def describe(data):
    result = []
    for kind in "MKI":
        subset = [r for r in data if r["mode"] == kind]
        d = dict(mode=kind, cases=len(subset))
        for field in (
            "images",
            "integer",
            "bad_integer",
            "over_one",
            "over_004",
            "reversals",
            "repeats",
            "same_as_manual",
        ):
            v = [r[field] for r in subset]
            d[field] = sum(v) if None not in v else None
        for field in ("max_byte", "worst_px", "max_end_px"):
            d[field] = max(r[field] for r in subset)
        costs = [r["motion_cost_us"] for r in subset]
        d["median_mutation_us"] = median(costs) if None not in costs else None
        result.append(d)
    return result


def check(folder, collect=False, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if collect:
        folder.mkdir(exist_ok=False, parents=True)
    measured = [*capture.FILES, "surface/coast/check.py"]
    with TemporaryDirectory() as d:
        generated = Path(d) / "raw"
        plans, groups = capture.cases(capture.plans())
        capture.store(generated, plans, groups)
        for f in sorted(generated.iterdir()):
            output = folder / f.name
            if collect:
                output.write_bytes(f.read_bytes())
            assert f.read_bytes() == output.read_bytes()
        info = dict(sources={key: sha(ROOT / key) for key in measured}, images={})
        data = []
        for scene, cases in groups.items():
            out = folder / (scene + ".csv")
            if collect:
                with out.open("wb") as stream:
                    subprocess.run(
                        [BIN, scene],
                        input=capture.tape(cases),
                        cwd=ROOT,
                        timeout=240,
                        env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                        stdout=stream,
                        check=True,
                    )
            rows = read_scene(out, scene, cases)
            data.extend(rows)
            info["images"][scene] = sha(out)
        meta = folder / "sources.json"
        if collect:
            info["binary"] = sha(BIN)
            info["library"] = sha(ROOT / "build/scroll.metallib")
            meta.write_text(json.dumps(info, sort_keys=True, indent=2) + "\n")
        prev = json.loads(meta.read_text())
        for key in ("binary", "library"):
            assert len(bytes.fromhex(prev.pop(key))) == 32
        assert prev == dict(sources=info["sources"], images=info["images"])
        stats = describe(data)
        for name, rows in (("images.csv", data), ("summary.csv", stats)):
            file = Path(d) / name
            write_table(file, rows)
            if collect or write:
                (folder / name).write_bytes(file.read_bytes())
            assert (folder / name).read_bytes() == file.read_bytes()
    return dict(
        eligible=sum(r["eligible"] for r in plans),
        replaceable=sum(r["extra_submissions"] for r in plans),
        images=sum(r["images"] for r in data),
        results=stats,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    print(json.dumps(check(args.folder, args.collect, args.write), sort_keys=True))
