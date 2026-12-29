"""Link and run the no-window cross-check on a second Apple silicon Mac."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "build/tile"
PLAN = ROOT / "plan.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def check(plan, folder, targets):
    matches = []
    for item in plan["images"]:
        scene, arm, shape = item["scene"], item["arm"], item["shape"]
        if arm not in targets:
            continue
        name = f"{scene}-{arm}"
        data = (ROOT / "inputs" / (name + ".txt")).read_bytes()
        assert hashlib.sha256(data).hexdigest() == plan["tapes"][name]
        output = subprocess.check_output(
            [BIN / "main", "--verify", scene, str(shape)],
            cwd=ROOT,
            input=data,
            timeout=180,
            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
        )
        rows = list(csv.DictReader(io.StringIO(output.decode("ascii"))))
        offsets = [int(s.split()[1]) for s in data.splitlines()[1:]]
        assert len(offsets) == len(rows) == item["steps"]
        for i, (q, row) in enumerate(zip(offsets, rows)):
            assert int(row["i"]) == i and int(row["q16"]) == q
            assert (
                int(row["bytes"])
                == 4 * {"cards": 1531 * 961, "list": 1440 * 900, "edge": 801 * 127}[scene]
            )
            assert len(bytes.fromhex(row["sha256"])) == 32
            assert not any(int(row[f + "_diff"]) for f in ("linear", "direct", "row"))
        actual = hashlib.sha256(output).hexdigest()
        if actual != item["sha256"]:
            (folder / (name + ".images.csv")).write_bytes(output)
        print(
            f"{name}    {len(rows)} exact same-device matches    reference Mac digest {'matched' if actual == item['sha256'] else 'different'}",
            flush=True,
        )
        matches.append({**item, "sha256": actual})
    return matches


def measure(plan, folder, info):
    logs = []
    energy = folder / "energy.csv"
    with energy.open("wb") as f:
        meter = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            time.sleep(0.75)
            for i, (block, scene, arm) in enumerate(plan["schedule"], 1):
                if meter.poll() is not None or f.tell() == 0:
                    raise RuntimeError("Meter unavailable")
                code, shape = plan["variants"][arm]
                label = f"{scene}-{arm}"
                name = f"{label}-{block}"
                data = (ROOT / "inputs" / (label + ".txt")).read_bytes()
                assert hashlib.sha256(data).hexdigest() == plan["tapes"][label]
                r = subprocess.run(
                    [BIN / "main", code, scene, str(shape)],
                    input=data,
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    timeout=60,
                )
                if r.stdout:
                    header, body = r.stdout.split(b"\n", 1)
                    meta = json.loads(header)
                    path = folder / (name + ".csv.gz")
                    path.write_bytes(gzip.compress(body, mtime=0))
                    meta.update(
                        trial=name,
                        index=i,
                        block=block,
                        arm=arm,
                        shape=shape,
                        scene=scene,
                        status=r.returncode,
                        sha256=sha(path),
                    )
                    save(folder / (name + ".json"), meta)
                    print(i, name, meta["count"], "thermal", meta["thermal"], flush=True)
                    assert meta["thermal"] < 2 and meta["code"] == code
                    logs.append(meta)
                r.check_returncode()
                if not r.stdout or meter.poll() is not None:
                    raise RuntimeError("Missing trial or power sample")
            time.sleep(0.4)
        finally:
            meter.terminate()
            info.update(meter_status=meter.wait(timeout=5), meter_sha256=sha(energy))
            save(folder / "environment.json", info)
    assert info["meter_status"] == 0 and len(logs) == 36
    print("Median process totals over each full replay. GPU power requires the interval audit.")
    for scene in ("list", "cards"):
        for arm in "ABC":
            subset = [r for r in logs if r["scene"] == scene and r["arm"] == arm]
            cpu = median(r["cpu_s"] for r in subset) * 1e3
            memory = median(r["end_bytes"] for r in subset) / 2**20
            energy = median(r["energy_nj"] for r in subset) / 1e6
            print(f"{scene} {arm}   CPU {cpu:.1f} ms   end {memory:.2f} MiB   process {energy:.1f} mJ")


def main():
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable assertions and unset MTL_DEBUG_LAYER.")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--time",
        action="store_true",
        help="After validation, collect 36 trials and power (about 9 minutes).",
    )
    mode.add_argument(
        "--quick",
        action="store_true",
        help="Only verify the selected dispatch at the original positions.",
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        folder = args.out.resolve()
        folder.mkdir(parents=True, exist_ok=False)
    else:
        folder = Path(tempfile.mkdtemp(prefix="run-", dir=ROOT))
    plan = json.loads(PLAN.read_text())
    machine = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    info = dict(
        machine=machine,
        os=platform.mac_ver()[0],
        kit_sha256=sha(ROOT / "KIT.sha256"),
        plan_sha256=sha(PLAN),
        schedule=plan["schedule"],
        pick=plan["pick"],
        images=[],
        source={f: sha(ROOT / f) for f in plan["sources"]},
    )
    save(folder / "environment.json", info)
    print(f"Testing {machine}. Only offscreen textures are used.\nResults in {folder}", flush=True)
    info["images"] = check(plan, folder, "B" if args.quick else "ABC")
    save(folder / "environment.json", info)
    if args.time:
        measure(plan, folder, info)
    print("Finished. The test does not measure display cadence or physical input.")


if __name__ == "__main__":
    main()
