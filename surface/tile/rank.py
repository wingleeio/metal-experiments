"""Score the matched exploration runs. Lower worst-page GPU time is better."""

from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.tile.search import (
    HERE,
    ROOT,
    PAGES,
    SCENES,
    SHAPES,
    FILES,
    digest,
    encoded,
    reference,
    sha,
)
from surface.compact.inputs import positions
from analyze import write_table

CODES = "MDR"
ROUNDS = 6
KEYS = tuple((code, i) for i in range(len(SHAPES)) for code in CODES)


def schedule(block):
    pair = (block - 1) // 2
    stride = (7, 11, 13)[pair]
    order = [KEYS[(i * stride + pair * 11) % len(KEYS)] for i in range(len(KEYS))]
    assert len(set(order)) == len(KEYS)
    return order if block % 2 else order[::-1]


def checked_sources(files, expected):
    assert set(files) == set(expected)
    for name, fingerprint in files.items():
        assert len(bytes.fromhex(fingerprint)) == 32
        if not name.startswith("build/"):
            assert sha(ROOT / name) == fingerprint, name


def audit(folder):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    env = json.loads((folder / "environment.json").read_text())
    checked_sources(env["source"], FILES)
    assert env["shapes"] == [list(x) for x in SHAPES]
    assert env["samples"] == {s: digest(encoded(s)) for s in SCENES}
    assert env["images"] == [
        dict(scene=s, shape=i, api="load", images=len(positions(s)[1]), sha256=digest(reference(s)))
        for i in range(len(SHAPES))
        for s in SCENES
    ]
    assert env["timings"] == {s: sha(folder / (s + ".csv")) for s in PAGES}
    metrics = {}
    for s in PAGES:
        n = len(positions(s)[1])
        with (folder / (s + ".csv")).open() as f:
            data = list(csv.DictReader(f))
        assert len(data) == ROUNDS * len(KEYS)
        for j, r in enumerate(data):
            block, ordinal = divmod(j, len(KEYS))
            assert (int(r["block"]), int(r["ordinal"])) == (block + 1, ordinal + 1)
            path = r["code"], int(r["shape"])
            assert path == schedule(block + 1)[ordinal]
            x, y = SHAPES[path[1]]
            assert (x, y) == (int(r["x"]), int(r["y"]))
            assert x * y % int(r["simd"]) == 0 and x * y <= int(r["limit"])
            assert int(r["passes"]) == n and int(r["batches"]) == (n + 15) // 16
            assert 0 <= int(r["thermal"]) < 2
            assert 0 < float(r["gpu_s"]) <= float(r["wall_s"]) < 15 and 0 < float(r["cpu_s"]) < 15
        for code, i in KEYS:
            group = [r for r in data if (r["code"], int(r["shape"])) == (code, i)]
            assert len(group) == ROUNDS and len({r["bytes"] for r in group}) == 1
            stats = {
                k: median(float(r[k + "_s"]) * 1e6 / n for r in group) for k in ("cpu", "gpu", "wall")
            }
            metrics[s, code, i] = dict(**stats, bytes=int(group[0]["bytes"]))
    result = []
    for code, i in KEYS:
        x, y = SHAPES[i]
        row = dict(code=code, shape=i, x=x, y=y)
        for s in PAGES:
            t = metrics[s, code, i]
            row[s + "_relative"] = t["gpu"] / metrics[s, "M", 0]["gpu"]
            for k, v in t.items():
                row[s + "_" + k + ("_us" if k != "bytes" else "")] = v
        row["slower_ratio"] = max(row[s + "_relative"] for s in PAGES)
        row["max_bytes"] = max(row[s + "_bytes"] for s in PAGES)
        result.append(row)
    assert all(
        len({r[s + "_bytes"] for r in result if r["code"] == c}) == 1 for s in PAGES for c in CODES
    )
    result.sort(key=lambda r: r["slower_ratio"])
    for r in result:
        r["close"] = int(r["slower_ratio"] <= 1.02 * result[0]["slower_ratio"])
    pick = min((r for r in result if r["close"]), key=lambda r: (r["max_bytes"], r["slower_ratio"]))
    for r in result:
        r["chosen"] = int(pick is r)
    return result, pick


def verify(folder, write=False):
    rows, pick = audit(folder)
    with TemporaryDirectory() as d:
        p = Path(d) / "ranking.csv"
        write_table(p, rows)
        report = folder / p.name
        if write:
            report.write_bytes(p.read_bytes())
        else:
            assert report.read_bytes() == p.read_bytes()
    return pick


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=HERE / "screen")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    print(json.dumps(verify(a.folder, a.write), sort_keys=True))
