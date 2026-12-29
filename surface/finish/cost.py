"""Rebuild the offscreen work schedules and check measurements at recorded positions."""

from __future__ import annotations
import argparse
from collections import defaultdict
import gzip
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.finish import replay, report
from surface.compact import report as accounting
from surface.compact.run import save, digest, sha, INPUTS, BIN, ROOT
from surface.compact.inputs import positions
from analyze import write_table

HERE = Path(__file__).resolve().parent
PATHS = ("extended", "finish")
SCENES = ("list", "cards")
WORK = ("whole", "ends")
FILES = [
    *INPUTS,
    "surface/compact/report.py",
    "src/Glide.h",
    "surface/finish/experimental.h",
    "surface/finish/replay.c",
    "surface/finish/replay.py",
    "surface/finish/COST.md",
    "surface/finish/cost.py",
]


def plan():
    for block in range(4):
        for workload in WORK[:: (-1) ** block]:
            for scene in SCENES[:: (-1) ** block]:
                forward = (block + WORK.index(workload) + SCENES.index(scene)) % 2 == 0
                for path in PATHS[:: 1 if forward else -1]:
                    yield block + 1, workload, scene, path


def sequences(native, paths=PATHS):
    needed = {"direct_extended-01", "list_extended-01"}
    for group, name, scene, m, frames, audit in replay.apply(native):
        if name not in needed:
            continue
        needed.remove(name)
        assert not audit["changed"] and not audit["pending"]
        assert scene in SCENES and len({r["generation"] for r in frames}) == 1
        for path in paths:
            seq = []
            legs = defaultdict(list)
            settled = {}
            for r in frames:
                if not r["measured"]:
                    continue
                q, pending = r["variants"][path]
                terminal = int(r["event_flags"]) & 5 == 5
                if terminal:
                    packet = (r["input"], r["generation"], r["event_flags"])
                    exact = not pending and q == replay.recover(r["source_offset"])
                    if packet in settled:
                        assert exact and q == settled[packet]
                        assert path in ("finish", "taper")
                        continue
                    if exact and r["actual"] > 0:
                        settled[packet] = q
                    legs[packet].append((r["commit"], q))
                else:
                    assert r["variants"][path] == r["variants"]["extended"]
                seq.append((r["commit"] - m["start"], q))
            assert len(legs) == len(settled) == 4
            duration = m["end"] - m["start"]
            if path == "extended":
                assert (duration, seq) == positions(scene)
            else:
                assert len(seq) < m["submitted"]
            yield ("whole", scene, path), (duration, seq)
            ends = []
            for i, leg in enumerate(list(legs.values()) * 32):
                for at, q in leg:
                    delta = at - leg[0][0]
                    assert 0 <= delta < 0.099
                    ends.append(((i + 0.05) * 0.1 + delta, q))
            yield ("ends", scene, path), (12.8, ends)
        if not needed:
            break
    assert not needed


def inputs(paths=PATHS):
    with TemporaryDirectory() as d:
        exe = Path(d) / "replay"
        report.compile_native(exe)
        return dict(sequences(exe, paths))


def encode(tape):
    dur, seq = tape
    assert 0 < len(seq) <= 4096 and 0 <= seq[0][0] < seq[-1][0] < dur < 20
    assert all(a[0] < b[0] for a, b in zip(seq, seq[1:]))
    return (f"{len(seq)} {dur:.9f}\n" + "".join(f"{dt:.9f} {q}\n" for dt, q in seq)).encode("ascii")


def key(block, work, scene, path):
    return f"{work}-{scene}-{path}-{block}"


def checks(tapes):
    return {"-".join(k): digest(encode(t)) for k, t in tapes.items()}


def run(folder):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Validation is a separate run. Use assertions.")
    data = inputs()
    folder.mkdir(exist_ok=False, parents=True)
    info = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        system=platform.mac_ver()[0],
        schedule=list(plan()),
        sources={k: sha(ROOT / k) for k in FILES},
        positions=checks(data),
    )
    save(folder / "environment.json", info)
    energy = folder / "energy.csv"
    with energy.open("wb") as f:
        meter = subprocess.Popen([BIN / "energy", "--residency"], stdout=f, cwd=ROOT)
        try:
            time.sleep(0.75)
            for index, (block, work, scene, path) in enumerate(plan(), 1):
                name = key(block, work, scene, path)
                if meter.poll() is not None or not f.tell():
                    raise RuntimeError("No energy measurements")
                result = subprocess.run(
                    [BIN / "test", "M", scene],
                    cwd=ROOT,
                    input=encode(data[work, scene, path]),
                    stdout=subprocess.PIPE,
                    timeout=40,
                )
                if result.stdout:
                    header, raw = result.stdout.split(b"\n", 1)
                    record = json.loads(header)
                    log = folder / (name + ".csv.gz")
                    log.write_bytes(gzip.compress(raw, mtime=0))
                    record.update(
                        trial=name,
                        index=index,
                        block=block,
                        work=work,
                        path=path,
                        scene=scene,
                        status=result.returncode,
                        sha256=sha(log),
                    )
                    save(folder / (name + ".json"), record)
                    print(index, name, record["count"], "thermal", record["thermal"], flush=True)
                    assert record["thermal"] < 2
                result.check_returncode()
                if not result.stdout or meter.poll() is not None:
                    raise RuntimeError("Missing sample")
            time.sleep(0.4)
        finally:
            meter.terminate()
            info.update(meter_status=meter.wait(timeout=5), meter_sha256=sha(energy))
            save(folder / "environment.json", info)
        assert info["meter_status"] == 0


def stat_tables(rows):
    summary = []
    changes = []
    for workload in WORK:
        for scene in SCENES:
            groups = []
            for path in PATHS:
                subset = [
                    r for r in rows if (r["work"], r["scene"], r["path"]) == (workload, scene, path)
                ]
                assert [r["block"] for r in subset] == [1, 2, 3, 4]
                groups.append(subset)
                entry = dict(work=workload, scene=scene, path=path, blocks=4)
                for k in (
                    "count",
                    "seconds",
                    "energy_coverage",
                    "waited",
                    "late_period",
                    "gpu_after_period",
                    *accounting.METRICS,
                ):
                    values = [r[k] for r in subset]
                    entry[k] = (
                        None
                        if None in values
                        else (sum if k in ("waited", "late_period", "gpu_after_period") else median)(
                            values
                        )
                    )
                summary.append(entry)
            for metric in ("count", *accounting.METRICS):
                a, b = ([r[metric] for r in group] for group in groups)
                if None in a + b or min(a) <= 0:
                    continue
                delta = [y - x for x, y in zip(a, b)]
                changes.append(
                    dict(
                        work=workload,
                        scene=scene,
                        metric=metric,
                        lower=sum(d < 0 for d in delta),
                        higher=sum(d > 0 for d in delta),
                        median_delta=median(delta),
                        paired_pct=median(100 * d / x for d, x in zip(delta, a)),
                        **{f"delta_{i}": d for i, d in enumerate(delta, 1)},
                    )
                )
    return {"trials.csv": rows, "summary.csv": summary, "changes.csv": changes}


def audit(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    tapes = inputs()
    info = json.loads((folder / "environment.json").read_text())
    assert info["schedule"] == [list(k) for k in plan()] and info["positions"] == checks(tapes)
    assert not info["meter_status"] and info["meter_sha256"] == sha(folder / "energy.csv")
    assert set(info["sources"]) == set(FILES)
    # The equal-step run predates the duplicate-target fix and the tapered
    # comparison. Never run the archive. Verify the measured sources and
    # independently regenerate identical Q16 schedules using today's code.
    archived = {}
    if (folder / "inputs.tar.gz").exists():
        with tarfile.open(folder / "inputs.tar.gz") as original:
            for item in original:
                assert (
                    item.isfile()
                    and item.size < 65536
                    and item.name in FILES
                    and item.name not in archived
                )
                archived[item.name] = digest(original.extractfile(item).read())
        assert set(archived) == {
            "surface/compact/report.py",
            "src/Glide.h",
            "surface/finish/replay.c",
            "surface/finish/replay.py",
            "surface/finish/cost.py",
        }
    for file, digest_value in info["sources"].items():
        assert len(bytes.fromhex(digest_value)) == 32
        if not file.startswith("build/"):
            assert digest_value == archived.get(file, sha(ROOT / file)), file
    samples = accounting.meter(folder)
    end = 0
    rows = []
    for index, spec in enumerate(plan(), 1):
        block, work, scene, path = spec
        name = key(*spec)
        meta = json.loads((folder / (name + ".json")).read_text())
        assert meta["path"] == path and meta["work"] == work
        result = accounting.trial(
            folder,
            index,
            (block, scene, "M"),
            samples,
            end,
            name=name,
            schedule=tapes[work, scene, path],
        )
        result.update(path=path, work=work)
        rows.append(result)
        end = meta["end"]
    assert len(rows) == 32
    with TemporaryDirectory() as d:
        for title, values in stat_tables(rows).items():
            file = Path(d) / title
            write_table(file, values)
            if write:
                (folder / title).write_bytes(file.read_bytes())
            else:
                assert file.read_bytes() == (folder / title).read_bytes(), title
    return dict(
        runs=len(rows),
        submitted=sum(r["count"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "cost")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--measure", action="store_true")
    mode.add_argument("--write", action="store_true")
    a = p.parse_args()
    if a.measure:
        run(a.folder)
    print(json.dumps(audit(a.folder, a.write or a.measure), sort_keys=True))
