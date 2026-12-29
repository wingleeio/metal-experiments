#!/usr/bin/env python3
"""Run isolated, matched display tests in a logged-in desktop. No personal input."""

import argparse
import json
from pathlib import Path
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import measure


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def visible_trial(exe, folder, label, flags, iteration, duration, warmup, suite):
    """Retry only a documented occlusion. Keep every invalid attempt."""
    name = f"{label}-{iteration:02}"
    log = folder / (name + ".json")
    for attempt in range(1, 4):
        try:
            return measure.one(exe, folder, label, flags, iteration, duration, warmup, suite)
        except SystemExit:
            if not log.exists() or attempt == 3:
                raise
            m = json.loads(log.read_text())
            if (
                m["exit_status"] != 3
                or m["errors"]
                or m["overflow"]
                or (m["visible_start"] and m["visible_end"] and not m["occlusions"])
            ):
                raise
            target = folder / "occluded" / str(attempt)
            target.mkdir(exist_ok=True, parents=True)
            for path in (log, folder / (name + ".csv.gz")):
                if (target / path.name).exists():
                    raise
                path.rename(target / path.name)
            if "asleep 1" in sp.check_output([ROOT / "build/display"], text=True):
                raise
            print("Occluded, repeating this launch on the same screen.", flush=True)


def screen(name, folder, plan=None, *, executable=None):
    if plan is None:
        plan = json.loads((ROOT / "floor/plan.json").read_text())[name]
    if folder.exists():
        raise SystemExit("Choose a new output directory.")
    folder.parent.mkdir(exist_ok=True, parents=True)
    display = sp.check_output([ROOT / "build/display"], text=True).splitlines()
    if any("asleep 1" in line for line in display):
        raise SystemExit("Display asleep. Repeat in an active desktop.")
    energy = folder.with_suffix(".energy.csv")
    flags = {key: (plan["base"] + " " + case).strip() for key, case in plan["cases"].items()}
    measure.PAIRS = {name: flags}
    sys.argv = ["measure.py", name, "--folder", str(folder)]
    for option in ("seconds", "warmup", "seed", "rounds"):
        sys.argv.extend(["--" + option, str(plan[option])])
    meter = ROOT / "build/energy"
    with energy.open("x") as stream:
        p = sp.Popen([meter, "--residency"], stdout=stream)
    try:
        measure.main(visible_trial, executable=executable)
    finally:
        p.terminate()
        status = p.wait(timeout=10)
        if folder.joinpath("environment.json").exists():
            energy.replace(folder / "energy.csv")
            meta = folder / "environment.json"
            env = json.loads(meta.read_text())
            plan["order"] = list(plan["cases"])
            env.update(
                plan=plan,
                display=display,
                energy_sha256=measure.sha(folder / "energy.csv"),
                meter_sha256=measure.sha(meter),
                meter_status=status,
            )
            write(meta, env)
        if status:
            raise RuntimeError("Power sampler failed. Keep the raw data.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=json.loads((ROOT / "floor/plan.json").read_text()))
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    screen(args.suite, args.folder.resolve())
