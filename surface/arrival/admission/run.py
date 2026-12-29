"""Price full-delivery clients with two protected policies on private Metal targets."""

from __future__ import annotations
import argparse, csv, gzip, io, json, os, platform, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.admission import source, schedule
from surface.arrival.admission.source import HERE, BUILD, ROOT
from surface.arrival.images import digest, sha, save
from surface.bands.run import quality
from surface.tile.rank import checked_sources

FILES = (
    source.FILES
    + schedule.FILES
    + [
        "surface/arrival/admission/run.py",
        "surface/arrival/admission/schedule.py",
        "surface/arrival/cost/m5/R.images.csv",
        "lab/score.py",
    ]
)
REF = ROOT / "surface/arrival/cost/m5/R.images.csv"


def validate(pics, reference):
    with REF.open() as f:
        compare = list(csv.DictReader(f))
    data = list(csv.DictReader(io.StringIO(pics.decode())))
    positions = [(i / 120.0, int(r["q16"])) for i, r in enumerate(compare)]
    q = quality(data, compare, positions, 1531, 961)
    assert q["count"] == 1215 and not q["hash_differences"] and q["max_error"] <= 1
    return dict(**q, sha256=digest(pics), expected=sha(REF), owner=reference)


def client(root, arm, phase, input, *, audit=False):
    return subprocess.check_output(
        [root / "run", arm, str(phase), "audit" if audit else "run"],
        input=input,
        cwd=ROOT,
        timeout=300 if audit else 75,
        env={**os.environ, "MTL_DEBUG_LAYER": "1" if audit else "0"},
    )


def run(folder, probe=False, check=False):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable assertions. Disable GPU validation for timing.")
    folder.mkdir(exist_ok=False, parents=True)
    meta = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        source={k: sha(ROOT / k) for k in FILES},
        images={},
        log={},
        scripts={},
        probe=probe,
    )
    tapes = {}
    for owner in "RG":
        root = BUILD / owner
        _, scripts = schedule.tape(root / "replay")
        tapes[owner] = {k: schedule.encode(payload) for k, payload in scripts.items()}
        meta["scripts"][owner] = {k: digest(b) for k, b in tapes[owner].items()}
        pics = client(root, owner, 0, tapes[owner]["normal"], audit=True)
        (folder / (owner + ".csv")).write_bytes(pics)
        q = meta["images"][owner] = validate(pics, owner)
        print(owner, q["count"], "frames validated", q["peak_px"], "px", flush=True)
    assert tapes["R"] == tapes["G"]
    if check:
        print("Input, position and pixel checks passed.")
        return
    plan = list(schedule.ordering())
    if probe:
        plan = [r for r in plan if r[1] == 1 and r[0] == "stress"]
    meta["schedule"] = plan
    output = folder / "energy.csv"
    logs = meta["log"]
    with output.open("xb") as f:
        meter = subprocess.Popen([BUILD / "energy", "--residency"], stdout=f)
        try:
            for n, (scenario, block, phase, arm) in enumerate(plan, 1):
                assert meter.poll() is None
                key = f"{scenario}-{block}-{arm}"
                k = "R" if arm == "R" else "G"
                result = client(BUILD / k, arm, phase, tapes[k][scenario])
                p = folder / (key + ".log.gz")
                p.write_bytes(gzip.compress(result, mtime=0))
                info = json.loads(result.split(b"\n", 1)[0])
                assert info["arm"] == arm and info["phase"] == phase
                logs[key] = sha(p)
                print(n, key, info["attempts"], info["thermal"], info["incomplete"], flush=True)
                save(folder / "environment.json", meta)
        finally:
            meter.terminate()
            meta["status"] = meter.wait(timeout=10)
    assert meta["status"] == 0
    meta["meter"] = sha(output)
    save(folder / "environment.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true")
    mode.add_argument("--images-only", action="store_true")
    a = p.parse_args()
    run(a.folder.resolve(), a.probe, a.images_only)
