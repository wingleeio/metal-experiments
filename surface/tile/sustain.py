"""Measure the two validated kernels at equal throughput on a shared queue."""

from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.tile import rank, search
from surface.tile.search import HERE, ROOT, BIN, PAGES, encoded, sha, digest, save
from surface.compact.report import meter, power, states
from analyze import write_table

FILES = [
    *search.FILES,
    "surface/tile/LOAD.md",
    "surface/tile/load.sh",
    "surface/tile/load-pair.patch",
    "surface/tile/sustain.py",
    "build/tile/paired.m",
    "build/tile/paired",
]


def order(scene):
    group = "MDDM" * 2 if scene == "list" else "DMMD" * 2
    return "I" + group + "I" + group + "I"


def run(folder):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable Python assertions and leave validation for image tests")
    choice = rank.verify(HERE / "screen")
    assert (choice["code"], choice["shape"]) == ("D", 6)
    folder.mkdir(parents=True, exist_ok=False)
    info = search.environment()
    info["source"] = {f: sha(ROOT / f) for f in FILES}
    info["orders"] = {s: order(s) for s in PAGES}
    info["results"] = {}
    save(folder / "environment.json", info)
    with (folder / "energy.csv").open("wb") as f:
        proc = subprocess.Popen([BIN / "energy", "--residency"], cwd=ROOT, stdout=f)
        try:
            # Do not start a measured block before the sampler has produced
            # two complete periods. A fixed startup allowance can be too short.
            deadline = time.monotonic() + 10
            while f.tell() < 250 and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            if f.tell() < 250:
                raise RuntimeError("Missing meter intervals before the first block")
            for scene in PAGES:
                if proc.poll() is not None or f.tell() == 0:
                    raise RuntimeError("No power samples")
                path = folder / (scene + ".csv")
                with path.open("wb") as dest:
                    subprocess.run(
                        [BIN / "paired", scene, order(scene), "0"],
                        cwd=ROOT,
                        input=encoded(scene),
                        stdout=dest,
                        timeout=180,
                        check=True,
                    )
                assert proc.poll() is None
                info["results"][scene] = sha(path)
                print(scene, "done", flush=True)
            time.sleep(0.4)
        finally:
            proc.terminate()
            info.update(meter_status=proc.wait(timeout=5), meter_sha256=sha(folder / "energy.csv"))
            save(folder / "environment.json", info)
        assert info["meter_status"] == 0


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    env = json.loads((folder / "environment.json").read_text())
    rank.checked_sources(env["source"], FILES)
    assert env["orders"] == {s: order(s) for s in PAGES}
    assert env["samples"] == {s: digest(encoded(s)) for s in search.SCENES}
    assert env["results"] == {s: sha(folder / (s + ".csv")) for s in PAGES}
    assert not env["meter_status"] and env["meter_sha256"] == sha(folder / "energy.csv")
    raw = meter(folder)
    trials = []
    paired = []
    totals = []
    end = 0.0
    for scene in PAGES:
        n = len(rank.positions(scene)[1])
        with (folder / (scene + ".csv")).open() as f:
            data = list(csv.DictReader(f))
        assert "".join(r["code"] for r in data) == order(scene)
        groups = {c: [] for c in "IMD"}
        for i, t in enumerate(data, 1):
            key = t["code"]
            active = key != "I"
            start = float(t["begin"])
            assert i == int(t["index"]) and start >= end
            end = float(t["end"])
            elapsed = end - start
            count = int(t["passes"])
            assert int(t["batches"]) == (n if active else 0) and count == 16 * int(t["batches"])
            assert elapsed >= 0.004 * n - 0.00002 and 0 <= int(t["thermal"]) < 2
            cpu, gpu = float(t["cpu_seconds"]), float(t["gpu_seconds"])
            assert (0 < gpu <= elapsed and cpu > 0) if active else gpu == 0
            cost = power(raw, start, end)
            assert cost["energy_coverage"] >= 0.8 and cost["gpu_mw"] > 0
            residency = states(raw, start, end)
            rec = dict(
                scene=scene,
                position=i,
                code=key,
                block=len(groups[key]) + 1,
                passes=count,
                seconds=elapsed,
                thermal=int(t["thermal"]),
                overruns=int(t["overruns"]),
                passes_per_s=count / elapsed,
                cpu_us=cpu * 1.0e6 / count if count else None,
                gpu_us=gpu * 1.0e6 / count if count else None,
                gpu_j=cost["gpu_mw"] * elapsed * 0.001,
                gpu_uj=cost["gpu_mw"] * elapsed * 1000 / count if count else None,
                gpu_on_pct=100 - residency["gpu_off_pct"] if residency else None,
                **cost,
            )
            groups[key].append(rec)
            trials.append(rec)
        for code, items in groups.items():
            assert len(items) == (3 if code == "I" else 8)
            summary = dict(scene=scene, code=code, blocks=len(items))
            for k in items[0]:
                if k in ("scene", "code", "block", "position"):
                    continue
                vals = [r[k] for r in items]
                summary[k] = (
                    None if None in vals else (sum if k in ("overruns", "passes") else median)(vals)
                )
            totals.append(summary)
        for metric in ("cpu_us", "gpu_us", "gpu_uj", "gpu_j", "gpu_mw", "passes_per_s"):
            delta = [100 * (d[metric] / m[metric] - 1) for m, d in zip(groups["M"], groups["D"])]
            paired.append(
                dict(
                    scene=scene,
                    metric=metric,
                    pairs=len(delta),
                    lower=sum(x < 0 for x in delta),
                    higher=sum(x > 0 for x in delta),
                    paired_pct=median(delta),
                    **{f"pct_{i}": v for i, v in enumerate(delta, 1)},
                )
            )
    with TemporaryDirectory() as d:
        for name, rows in (("trials", trials), ("changes", paired), ("summary", totals)):
            out = Path(d) / (name + ".csv")
            dest = folder / out.name
            write_table(out, rows)
            if write:
                dest.write_bytes(out.read_bytes())
            else:
                assert dest.read_bytes() == out.read_bytes(), name
    return dict(
        blocks=len(trials),
        frames=sum(t["passes"] for t in trials),
        overruns=sum(t["overruns"] for t in trials),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "load")
    m = p.add_mutually_exclusive_group()
    m.add_argument("--measure", action="store_true")
    m.add_argument("--write", action="store_true")
    opts = p.parse_args()
    if opts.measure:
        run(opts.folder)
    print(json.dumps(verify(opts.folder, opts.measure or opts.write), sort_keys=True))
