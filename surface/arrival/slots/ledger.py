"""Run diagnostic memory probes separately from the timed stream."""

from __future__ import annotations
import argparse, hashlib, json, os, platform, subprocess
from pathlib import Path


def plan():
    for i in (1, 2, 3):
        order = "DMXZ" if i % 2 else "ZXMD"
        for arm in order:
            if arm in "DX":
                yield arm, "empty", i
            yield arm, "first", i
    for arm in "DMXZ":
        yield arm, "paced", 1


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(folder):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Require assertions, no inherited validation.")
    folder.mkdir(parents=True, exist_ok=False)
    binary = Path("build/slots/ledger")
    meta = dict(
        inputs={str(k): sha(k) for k in (binary, Path("KIT.sha256"), Path("normal.tape"))},
        os=platform.mac_ver()[0],
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        cases={},
    )
    for k, mode, n in plan():
        key = f"{k}-{mode}-{n}"
        data = subprocess.check_output(
            [binary, k, mode],
            input=Path("normal.tape").read_bytes() if mode == "paced" else b"",
            env={**os.environ, "MTL_DEBUG_LAYER": "0"},
            timeout=45,
        )
        target = folder / (key + ".csv")
        target.write_bytes(data)
        meta["cases"][key] = sha(target)
        (folder / "environment.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        print(key, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    run(p.parse_args().folder.resolve())
