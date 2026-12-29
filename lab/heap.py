#!/usr/bin/env python3
"""Separate MallocStackLogging probes for synthetic precision scrolling on the lab's own presenters."""

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from score import ROOT, sha
from analyze import write_table
import allocations

SCHEDULE = ["link3", "link4", "worker4", "worker3", "worker3", "worker4", "link4", "link3"]


def generate():
    # Persistently pending two-pixel increments, one each 16.67 ms.
    lines = ["delivery_us,event_us,offset_q16,flags"]
    for j in range(300):
        t = 50000 + round(j * 1e6 / 60)
        lines.append(f"{t + 250},{t},{2 * (j + 1) * 65536},3")
    return "\n".join(lines) + "\n"


def arguments(case, indexed=False):
    return (
        [
            "--input",
            "replay",
            "--replay-motion",
            "coast.csv",
            "--mode",
            "glide-map" if indexed else "glide-linear",
            "--filter",
            "paced",
        ]
        + (
            ["--driver", "demand", "--drawables", "2", "--retry-final"]
            if case.startswith("worker")
            else []
        )
        + (["--metal4"] if case.endswith("4") else [])
        + (["--submit-on-worker"] if indexed and case.startswith("worker") else [])
        + (["--cards", "--width", "1531", "--height", "961", "--confirm-first"] if indexed else [])
    )


def run(folder, indexed=False):
    folder.mkdir(exist_ok=False, parents=True)
    (folder / "coast.csv").write_text(generate())
    with (folder / "call-sites.txt").open("w") as f:
        subprocess.run(
            [sys.executable, "scripts/call_sites.py", "build/scroll"], stdout=f, cwd=ROOT, check=True
        )
    with tempfile.TemporaryDirectory(prefix="markers-", dir=ROOT / "build") as work:
        variants = {}
        for worker in (False, True):
            base = Path(work) / ("worker" if worker else "link")
            base.mkdir()
            exe, h = allocations.build(base, worker)
            (base / "coast.csv").write_text(generate())
            variants[worker] = (exe, h)
        for i, case in enumerate(SCHEDULE):
            exe, h = variants[case.startswith("worker")]
            allocations.trace(exe, h, f"{case}-{i + 1:02}", folder, 7, False, arguments(case, indexed))
    manifest = {
        str(p.relative_to(ROOT)): sha(p)
        for p in [
            *sorted((ROOT / "src").glob("*")),
            ROOT / "scripts/allocations.py",
            ROOT / "scripts/call_sites.py",
            ROOT / "build.sh",
            ROOT / "lab/heap.py",
        ]
        if p.is_file()
    }
    (folder / "manifest.json").write_text(
        json.dumps(
            dict(files=manifest, exe=sha(ROOT / "build/scroll"), calls=sha(folder / "call-sites.txt")),
            indent=2,
        )
        + "\n"
    )


def analyze(folder, indexed=False):
    assert (folder / "coast.csv").read_text() == generate()
    meta = json.loads((folder / "manifest.json").read_text())
    assert sha(folder / "call-sites.txt") == meta["calls"]
    records = []
    for i, case in enumerate(SCHEDULE):
        key = f"{case}-{i + 1:02}"
        m = json.loads((folder / (key + ".json")).read_text())
        file = folder / (key + ".csv")
        assert sha(file) == m["csv_sha256"] and m["arguments"][4:] == arguments(case, indexed)
        assert m["begin"] == 60 and m["end_exclusive"] == 180 and m["submissions"] == 120
        with file.open() as f:
            rows = list(csv.DictReader(f))
        assert len(rows) > 0 and sum(int(r["events"]) for r in rows) == m["events"]
        assert sum(int(r["events"]) * int(r["block_bytes"]) for r in rows) == m["bytes"]
        assert any("CAMetalDrawable" in r["next_external_frame"] for r in rows)
        assert all(r["kind"] in ("ALLOC", "VM_ALLOC") for r in rows)
        vm = [r for r in rows if r["kind"] == "VM_ALLOC"]
        virtual = sum(int(r["events"]) * int(r["block_bytes"]) for r in vm)
        pages = sum(int(r["events"]) for r in vm)
        records.append(
            dict(
                case=key,
                submissions=120,
                records=m["events"],
                bytes=m["bytes"],
                heap_events_per_frame=(m["events"] - pages) / 120,
                heap_bytes_per_frame=(m["bytes"] - virtual) / 120,
                vm_events=pages,
                vm_bytes=virtual,
            )
        )
    return records


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--measure", action="store_true")
    p.add_argument(
        "--map", action="store_true", help="Use indexed compute on cards with serial worker submission."
    )
    args = p.parse_args()
    if args.measure:
        run(args.folder, args.map)
    result = analyze(args.folder, args.map)
    if args.measure:
        write_table(args.folder / "summary.csv", result)
    print(result)
