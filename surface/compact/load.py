"""Collect or audit hardware throughput for the same recorded uniforms in classic Metal."""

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
from surface.compact.run import (
    ROOT,
    HERE,
    BIN,
    SIZES,
    CASES,
    ORDERS,
    encoded,
    check_images,
    sha,
    metadata,
    save,
    digest,
)
from surface.compact.report import meter, power, states, write_table, NAMES

FILES = ("LOAD.md", "load.m", "load.sh", "load.py")


def order(scene):
    seq = ORDERS if scene == "list" else ORDERS[2:] + ORDERS[:2]
    return "I" + "I".join(seq) + "I"


def run(out, frames):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable Python assertions, disable validation for timing")
    out.mkdir(parents=True, exist_ok=False)
    env = metadata()
    del env["schedule"]
    env["sources"].update({"surface/compact/" + k: sha(HERE / k) for k in FILES})
    env["sources"]["build/compact/load"] = sha(BIN / "load")
    for scene in SIZES:
        file = out / (scene + ".images.csv")
        with file.open("wb") as dest:
            subprocess.run(
                [BIN / "load", scene, "--verify"],
                input=encoded(scene),
                stdout=dest,
                timeout=150,
                check=True,
                cwd=ROOT,
                env={**os.environ, "MTL_DEBUG_LAYER": "1"},
            )
        assert file.read_bytes() == (frames / file.name).read_bytes(), ("pixels", scene)
        env["images"][scene] = check_images(scene, file)
        print("Classic and Metal 4 agree", scene, env["images"][scene]["steps"], flush=True)
    env["orders"] = {s: order(s) for s in CASES}
    save(out / "environment.json", env)
    with (out / "energy.csv").open("wb") as f:
        proc = subprocess.Popen([BIN / "energy", "--residency"], cwd=ROOT, stdout=f)
        try:
            time.sleep(0.75)
            for scene in CASES:
                assert proc.poll() is None and f.tell() > 0
                with (out / (scene + ".csv")).open("wb") as stream:
                    subprocess.run(
                        [BIN / "load", scene, order(scene)],
                        input=encoded(scene),
                        timeout=160,
                        check=True,
                        cwd=ROOT,
                        stdout=stream,
                    )
                assert proc.poll() is None
                print("Finished", scene, flush=True)
            time.sleep(0.4)
        finally:
            proc.terminate()
            env.update(meter_status=proc.wait(timeout=5), meter_sha256=sha(out / "energy.csv"))
            save(out / "environment.json", env)
        assert env["meter_status"] == 0


def reconstruct(out, frames):
    if not __debug__:
        raise RuntimeError("Keep Python assertions enabled.")
    env = json.loads((out / "environment.json").read_text())
    earlier = json.loads((frames / "environment.json").read_text())
    assert env["positions"] == {s: digest(encoded(s)) for s in SIZES}
    assert env["orders"] == {s: order(s) for s in CASES}
    expected = {**earlier["sources"], **{"surface/compact/" + k: sha(HERE / k) for k in FILES}}
    expected["build/compact/load"] = env["sources"]["build/compact/load"]
    assert len(bytes.fromhex(expected["build/compact/load"])) == 32
    assert env["sources"] == expected and env["images"] == earlier["images"]
    for scene in SIZES:
        file = out / (scene + ".images.csv")
        assert file.read_bytes() == (frames / file.name).read_bytes()
        assert env["images"][scene] == check_images(scene, file)
    assert not env["meter_status"] and env["meter_sha256"] == sha(out / "energy.csv")
    samples = meter(out)
    assert all(a["end"] == b["start"] for a, b in zip(samples, samples[1:]))
    previous = 0
    per, summary, paired = [], [], []
    for scene, (_, n, _, _) in CASES.items():
        with (out / (scene + ".csv")).open() as f:
            rows = list(csv.DictReader(f))
        assert "".join(r["code"] for r in rows) == order(scene)
        groups = {k: [] for k in ("I", *NAMES)}
        for i, b in enumerate(rows, 1):
            code = b["code"]
            groups[code].append(i)
            active = code != "I"
            t0, t1 = float(b["begin"]), float(b["end"])
            assert int(b["index"]) == i and previous < t0 < t1 and int(b["thermal"]) < 2
            previous = t1
            batches = int(b["batches"])
            passes = int(b["passes"])
            assert batches == (n if active else 0) and passes == batches * 16
            assert 0 <= int(b["overruns"]) <= batches
            cpu, gpu = float(b["cpu_seconds"]), float(b["gpu_seconds"])
            assert cpu > 0 and 0 <= gpu < t1 - t0 and (gpu > 0) == active
            cost = power(samples, t0, t1)
            assert cost["gpu_mw"] > 0 and 0.8 <= cost["energy_coverage"] <= 1.00001
            state = states(samples, t0, t1)
            per.append(
                dict(
                    scene=scene,
                    code=code,
                    block=len(groups[code]),
                    seconds=t1 - t0,
                    passes=passes,
                    passes_per_s=passes / (t1 - t0),
                    overruns=int(b["overruns"]),
                    thermal=int(b["thermal"]),
                    cpu_us=cpu * 1.0e6 / passes if active else None,
                    gpu_us=gpu * 1.0e6 / passes if active else None,
                    gpu_uj=cost["gpu_mw"] * 1000 * (t1 - t0) / passes if active else None,
                    gpu_on_pct=100 - state["gpu_off_pct"] if state else None,
                    **cost,
                )
            )
        trials = {k: [r for r in per if r["scene"] == scene and r["code"] == k] for k in groups}
        for k, group in trials.items():
            assert len(group) == (5 if k == "I" else 4)
            record = dict(scene=scene, code=k, blocks=len(group))
            for field in group[0]:
                if field in ("scene", "code", "block"):
                    continue
                values = [r.get(field) for r in group]
                record[field] = (
                    None
                    if None in values
                    else (sum if field in ("passes", "overruns") else median)(values)
                )
            summary.append(record)
        for ref in ("L", "M"):
            for k in NAMES:
                if k == ref:
                    continue
                for metric in ("cpu_us", "gpu_us", "gpu_mw", "gpu_uj"):
                    pcts = [(b[metric] / a[metric] - 1) * 100 for a, b in zip(trials[ref], trials[k])]
                    paired.append(
                        dict(
                            scene=scene,
                            baseline=ref,
                            code=k,
                            metric=metric,
                            pairs=len(pcts),
                            lower=sum(d < 0 for d in pcts),
                            median_change_pct=median(pcts),
                            **{"pct_" + str(i): v for i, v in enumerate(pcts, 1)},
                        )
                    )
    return {"blocks.csv": per, "summary.csv": summary, "paired.csv": paired}


def verify(out, frames, write=False):
    tables = reconstruct(out, frames)
    with TemporaryDirectory() as t:
        for file, rows in tables.items():
            path = Path(t) / file
            write_table(path, rows)
            if write:
                (out / file).write_bytes(path.read_bytes())
            else:
                assert (out / file).read_bytes() == path.read_bytes(), file
    return dict(
        passes=sum(r["passes"] for r in tables["blocks.csv"]),
        batches=sum(r["passes"] // 16 for r in tables["blocks.csv"]),
        overruns=sum(r["overruns"] for r in tables["blocks.csv"]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", nargs="?", type=Path, default=HERE / "throughput")
    p.add_argument("--frames", type=Path, default=HERE / "data")
    p.add_argument(
        "--collect", action="store_true", help="Run the offscreen hardware test in a fresh directory"
    )
    a = p.parse_args()
    if a.collect:
        run(a.directory, a.frames)
    print(json.dumps(verify(a.directory, a.frames, write=a.collect), sort_keys=True))
