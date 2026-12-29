"""Collect after validating the component kit. With no arguments, audit the archive."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
BIN = Path("build/component/resume")
INPUT = ("DMWake.m", "DMWake.h", "check.m", "resume.m", "run.py", "collect.sh")
KEYS = ("AH", "PE", "AB", "PH", "AE", "PB")
STATS = (
    "block,arm,warm,changed,idle,active,peak,extra,change,change_cpu,change_nj,"
    "capture,rest,start,prime_start,prime_end,cpu,nj,elapsed,thermal,last,retired,retire_cpu,sha256"
)
SAMPLES = "block,arm,index,q16,route,due,entry,returned,gpu_start,gpu_end"
PIXELS = "i,q16,sha256,max_error,different,numerator,denominator"


def order():
    # Each case appears twice at each position. Each ordered pair of
    # distinct cases occurs twice at adjacent positions within a block.
    for block in range(12):
        for step in (0, 1, 5, 2, 4, 3):
            yield block + 1, KEYS[(block + step) % 6]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def environment():
    return {
        "kit": sha(Path("KIT.sha256")),
        "device": sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
        "os": platform.mac_ver()[0],
        "sources": {name: sha(HERE / name) for name in INPUT},
        "native": {
            name: sha(BIN.parent / name)
            for name in (
                "bench.m",
                "Direct.h",
                "Arrival.h",
                "Glide.h",
                "Relay.h",
                "direct.metallib",
                "resume",
                "bridge-check",
            )
        },
    }


def reference(ref, meta):
    cfg = json.loads((ref / "environment.json").read_text())
    assert cfg["inputs"]["KIT.sha256"] == meta["kit"]
    assert cfg["machine"] == meta["device"] and cfg["os"] == meta["os"]
    for k, v in meta["native"].items():
        if k not in ("resume", "bridge-check"):
            assert v == cfg["inputs"]["build/component/" + k]
    bank = {}
    for arm in "AP":
        p = ref / (arm + ".csv")
        assert sha(p) == cfg["checks"][arm]["sha256"]
        bank[arm] = read(p)
        assert len(bank[arm]) == 1215
    assert [a["q16"] for a in bank["A"]] == [a["q16"] for a in bank["P"]]
    return bank


def invoke(arm, stream=None):
    return sp.check_output(
        [BIN, arm],
        input=stream,
        text=True,
        timeout=180,
        env={**os.environ, "MTL_DEBUG_LAYER": "1" if stream is not None else "0"},
    )


def collect(out, ref, probe, images_only):
    if os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Turn off inherited validation for timed launches.")
    if out.exists():
        raise FileExistsError(out)
    sp.run(["bash", HERE / "collect.sh"], check=True)
    meta = environment()
    bank = reference(ref, meta)
    out.mkdir(parents=True)
    for arm in "AP":
        stream = "".join(x["q16"] + "\n" for x in bank[arm])
        result = invoke(arm + "V", stream)
        p = out / (arm + ".csv")
        p.write_text(result)
        assert result.splitlines()[0] == PIXELS
        rows = read(p)
        assert len(rows) == 1215 and not any(int(x["max_error"]) or int(x["different"]) for x in rows)
        for native, cpu in zip(bank[arm], rows):
            assert native["q16"] == cpu["q16"]
            if not int(native["q16"]) % 65536:
                assert native["sha256"] == cpu["sha256"]
        print(arm, "1215 images matched byte reference", flush=True)
    assert (out / "A.csv").read_bytes() == (out / "P.csv").read_bytes()
    with (out / "processes.csv").open("x") as run, (out / "samples.csv").open("x") as sample:
        run.write(STATS + "\n")
        sample.write(SAMPLES + "\n")
        for block, arm in order():
            if images_only or (probe and block > 1):
                break
            r, *requests = invoke(arm).splitlines()
            assert (
                len(requests) == 8 and r.startswith(arm + ",") and r.count(",") == STATS.count(",") - 1
            )
            run.write(f"{block},{r}\n")
            for row in requests:
                assert row.count(",") == SAMPLES.count(",") - 2
                sample.write(f"{block},{arm},{row}\n")
            run.flush()
            sample.flush()
            print(block, arm, flush=True)
    meta["probe"] = probe
    meta["images_only"] = images_only
    meta["data"] = {
        name: sha(out / name) for name in ("A.csv", "P.csv", "processes.csv", "samples.csv")
    }
    (out / "environment.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?")
    cli.add_argument("--reference", type=Path)
    cli.add_argument("--collect", action="store_true")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--probe", action="store_true")
    group.add_argument("--images-only", action="store_true")
    a = cli.parse_args()
    if a.collect:
        if not a.folder:
            cli.error("Use a fresh result directory.")
        collect(a.folder, a.reference or Path("measure"), a.probe, a.images_only)
    elif a.probe or a.images_only:
        cli.error("Choose a collection size only with --collect.")
    if (HERE / "report.py").exists():
        from report import report

        if a.folder:
            report(a.folder, a.reference or Path("measure"))
        else:
            assert not a.reference
            for chip in ("m4", "m5"):
                report(HERE / chip, HERE.parent / chip, archive=True)
    elif not a.collect:
        sys.exit("Archive verification requires report.py from the full checkout.")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions.")
    main()
