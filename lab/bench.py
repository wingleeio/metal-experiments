#!/usr/bin/env python3
"""Repeat a predeclared Metal matrix with process-isolated trials."""

from pathlib import Path
import json, sys, subprocess as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import measure, analyze


def run():
    suites = json.loads((ROOT / "lab" / "matrix.json").read_text())
    if len(sys.argv) < 2 or sys.argv[1] not in suites:
        raise SystemExit("Choose a suite from " + ", ".join(suites))
    name = sys.argv[1]
    record = suites[name]
    measure.PAIRS = {name: record["paths"]}
    for param, value in [
        ("--rounds", record["rounds"]),
        ("--seconds", record["seconds"]),
        ("--warmup", record.get("warmup", 1)),
        ("--seed", record.get("seed", 453927)),
        ("--folder", ROOT / "lab" / "data" / name),
    ]:
        if param not in sys.argv:
            sys.argv.extend([param, str(value)])
    folder = Path(sys.argv[sys.argv.index("--folder") + 1])
    out = folder.with_suffix(".energy.csv")
    meter = None
    if record.get("energy"):
        if "--resume" in sys.argv:
            raise SystemExit("Restart energy measurement in a fresh directory.")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x") as stream:
            meter = sp.Popen([ROOT / "build/energy"], stdout=stream)
    try:
        measure.main()
    finally:
        if meter:
            meter.terminate()
            if meter.wait(timeout=10):
                raise RuntimeError("Power readout unavailable, retain trial artifacts.")
            if folder.exists() and (folder / "environment.json").exists():
                out.replace(folder / "energy.csv")
    config = folder / "environment.json"
    env = json.loads(config.read_text())
    env["plan"] = record
    env["display"] = sp.check_output([ROOT / "build/display"], text=True).splitlines()
    if meter:
        env["energy_sha256"] = measure.sha(folder / "energy.csv")
        env["meter_sha256"] = measure.sha(ROOT / "build/energy")
    config.write_text(json.dumps(env, indent=2) + "\n")
    analyze.process(folder)


if __name__ == "__main__":
    run()
