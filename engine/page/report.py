"""Verify cold preparation costs and source bytes for a retained page."""

from __future__ import annotations
import argparse, csv, hashlib, io, json, os, platform, subprocess
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "build/page"
FILES = (
    """
engine/page/PLAN.md engine/page/DMPagePaint.h engine/page/source.m engine/page/prepare.py engine/page/build.sh
engine/page/report.py engine/shared/DMDictionary.h surface/bands/Plan.h surface/bands/Cache.h
surface/compact/Dictionary.h src/Pack.h src/Pack.c src/Surface.h src/Usage.h src/scroll.dream
surface/relay/demo.m surface/composition/Timing.h surface/tile/Shapes.h engine/entry/application.sh
"""
).split()
BUILT = "source demo.m bench.m gpu.m check-images scroll.metallib ../relay/page ../tile/Renderer.m ../tile/libscroll.a".split()
KEYS = "arm width stored bytes cpu_ms wall_ms gpu_ms instructions energy_nj footprint peak graphics sha256".split()
ORDER = ("GCDN", "CNGD", "NDCG", "DGNC") * 2
METRICS = KEYS[4:-1]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stages():
    for i, order in enumerate(ORDER):
        for j, arm in enumerate(order):
            yield i + 1, j + 1, arm
    for j, arm in enumerate("AB"):
        yield 0, j + 1, arm


def write_rows(items, p, write):
    s = io.StringIO()
    w = csv.DictWriter(s, list(items[0]))
    w.writeheader()
    w.writerows(items)
    if write:
        p.write_bytes(s.getvalue().encode())
    assert p.read_bytes() == s.getvalue().encode()


def take(p):
    p.mkdir(parents=True)
    m = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        sources={f: sha(ROOT / f) for f in FILES},
        generated={n: sha(OUT / n) for n in BUILT},
    )
    rows = []
    for block, order, arm in stages():
        data = subprocess.check_output(
            [OUT / "source", arm], cwd=ROOT, timeout=20, env={**os.environ, "MTL_DEBUG_LAYER": "0"}
        )
        values = data.decode().strip().split(",")
        assert len(values) == len(KEYS)
        rows.append(dict(block=block, order=order, **dict(zip(KEYS, values))))
    write_rows(rows, p / "observations.csv", True)
    m["raw"] = sha(p / "observations.csv")
    (p / "environment.json").write_text(json.dumps(m, sort_keys=True, indent=2) + "\n")


def check(p, write):
    m = json.loads((p / "environment.json").read_text())
    assert m["sources"] == {f: sha(ROOT / f) for f in FILES}
    assert set(m["generated"]) == set(BUILT) and all(
        len(bytes.fromhex(v)) == 32 for v in m["generated"].values()
    )
    assert m["raw"] == sha(p / "observations.csv")
    rows = list(csv.DictReader((p / "observations.csv").open()))
    assert len(rows) == 34
    hashes = {}
    table = {}
    for r, (block, order, arm) in zip(rows, stages()):
        assert (int(r["block"]), int(r["order"]), r["arm"]) == (block, order, arm)
        width = 1531 if block else 1440
        stored = 907 if arm in "ND" else width
        assert int(r["width"]) == width and int(r["stored"]) == stored
        assert 4 * stored * 3074 <= int(r["bytes"]) <= 32 * 2**20
        assert len(bytes.fromhex(r["sha256"])) == 32
        assert hashes.setdefault(stored, (r["sha256"], r["bytes"])) == (r["sha256"], r["bytes"])
        v = {n: float(r[n]) for n in METRICS}
        assert v["peak"] >= v["footprint"] > 0 and 0 <= v["graphics"]
        assert min(v[h] for h in ("cpu_ms", "wall_ms", "instructions")) > 0 and v["energy_nj"] >= 0
        assert (v["gpu_ms"] > 0) == (arm in "GNA")
        table[block, arm] = v
    summaries = []
    pairs = []
    for arm in "GCND":
        data = dict(arm=arm)
        for n in METRICS:
            data[n] = round(median(table[b, arm][n] for b in range(1, 9)), 6)
        summaries.append(data)
        print(
            arm,
            "CPU, wall ms, process mJ, footprint, peak and graphics MiB",
            *[
                round(data[n] / scale, 3)
                for n, scale in (
                    ("cpu_ms", 1),
                    ("wall_ms", 1),
                    ("energy_nj", 1e6),
                    ("footprint", 2**20),
                    ("peak", 2**20),
                    ("graphics", 2**20),
                )
            ],
        )
    for a, k in ("GC", "ND", "CD", "GD", "GN"):
        for n in METRICS:
            x = [table[i, a][n] for i in range(1, 9)]
            y = [table[i, k][n] for i in range(1, 9)]
            pairs.append(
                dict(
                    control=a,
                    test=k,
                    metric=n,
                    lower=sum(v < u for u, v in zip(x, y)),
                    delta=round(median(v - u for u, v in zip(x, y)), 6),
                    percent=round(median(100 * (v / u - 1) for u, v in zip(x, y)), 6)
                    if min(x) > 0
                    else "",
                )
            )
    write_rows(summaries, p / "summary.csv", write)
    write_rows(pairs, p / "paired.csv", write)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, nargs="?", default=HERE / "m5")
    cli.add_argument("--collect", action="store_true")
    a = cli.parse_args()
    if a.collect:
        take(a.output)
    check(a.output, a.collect)
