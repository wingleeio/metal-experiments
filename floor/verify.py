#!/usr/bin/env python3
"""Rebuild every cost table and validate source manifests and excluded trials locally."""

from collections import Counter
import csv
import gzip
from hashlib import sha256
import itertools
import json
from pathlib import Path
import random
import shlex
import tarfile
from tempfile import TemporaryDirectory

import deltas
import queue_memory
import stop_pixels
import report
import work
from analyze import write_table
from score import sha
import heap

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "floor/data"
PLAN = json.loads((ROOT / "floor/plan.json").read_text())
SOURCES = {
    "1b77dd0": "scan",
    "9d1d861": "list-fixed cards-fixed list-saturated",
    "2c2c689": "list-pairs cards-pairs",
    "520c820": "idle front-occluded front-occluded-2",
    "81b7e38": "start pause stages slots front",
    "e6aa719": "list-materials cards-materials material drive0 drive1",
    "6af740c": "hold0 hold1 large sixty producer late",
    "c4b5d41": "list-lookup cards-lookup lookup contact",
    "9452737": "list-flat cards-flat index0 index1",
    "80ed969": "list-direct cards-direct cadence0 cadence1",
    "ed2134d": "sync0 sync1",
    "6ddfc3b": "api0 rail0 api1 rail1",
    "881a966": "list-m4 cards-m4",
}
PARTIAL = {"front-occluded": 5, "front-occluded-2": 8}


def source_hashes(revision):
    """Read individual files as bytes, never extract or run archived code."""
    result = {}
    with tarfile.open(DATA / "sources" / (revision + ".tar.gz")) as archive:
        for item in archive.getmembers():
            if item.isdir():
                continue
            path = Path(item.name)
            assert item.isfile() and not path.is_absolute() and ".." not in path.parts
            assert item.name not in result and item.size < 2**22
            result[item.name] = sha256(archive.extractfile(item).read()).hexdigest()
    return result


def validate_manifest(recorded, archive):
    assert "src/main.m" in recorded
    assert {k for k in archive if k.startswith("src/")} == {k for k in recorded if k.startswith("src/")}
    for k, digest in recorded.items():
        assert archive.get(k) == digest, k


def tables(folder, derived):
    with TemporaryDirectory() as dest:
        for name, rows in derived.items():
            out = Path(dest) / name
            write_table(out, rows)
            if out.read_bytes() != (folder / name).read_bytes():
                raise ValueError("Reconstructed values differ in " + str(folder / name))


def schedule(name, spec, env):
    plan = PLAN[name]
    assert env["suite"] == name and env["seed"] == plan["seed"]
    assert {k: v for k, v in spec.items() if k != "order"} == plan and spec.get(
        "order", list(plan["cases"])
    ) == list(plan["cases"])
    rng = random.Random(plan["seed"])
    order = list(plan["cases"])
    blocks = []
    for i in range(plan["rounds"]):
        if i % 2 == 0:
            rng.shuffle(order)
        else:
            order.reverse()
        blocks.append(order[:])
    assert env["schedule"] == blocks
    return [f"{key}-{i:02}" for i, row in enumerate(blocks, 1) for key in row]


def invalid(folder, path, name, expected_end):
    m = json.loads(path.read_text())
    p = PLAN[name]
    label = m["label"]
    assert path.stem == m["trial"] == label + f"-{m['iteration']:02}" and m["suite"] == name
    assert m["args"] == [
        "--seconds",
        str(float(p["seconds"])),
        "--warmup",
        str(float(p["warmup"])),
        *shlex.split(p["base"] + " " + p["cases"][label]),
    ]
    assert not m["overflow"] and not m["errors"]
    lost = bool(m["occlusions"] or not m["visible_start"] or not m["visible_end"])
    assert m["exit_status"] == (3 if expected_end else 0) and lost == expected_end
    trace = path.with_suffix(".csv.gz")
    assert sha(trace) == m["trace_sha256"]
    with gzip.open(trace, "rt") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == m["callbacks_total"]
    assert all(int(r["i"]) == i for i, r in enumerate(rows))
    if path.parent != folder:
        replacement = json.loads((folder / path.name).read_text())
        assert m["end"] <= replacement["start"] and m["args"] == replacement["args"]


def display(folder, archive, stats):
    env = json.loads((folder / "environment.json").read_text())
    validate_manifest(env["source_sha256"], archive)
    assert sha(folder / "energy.csv") == env["energy_sha256"] and env["meter_status"] == 0
    name = env["suite"]
    order = schedule(name, env["plan"], env)
    if folder.name in PARTIAL:
        assert name == "front"
        count = PARTIAL[folder.name]
        assert {p.stem for p in folder.glob("*-*.json")} == set(order[:count])
        assert len(list(folder.glob("*.csv.gz"))) == count
        for i, trial in enumerate(order[:count]):
            invalid(folder, folder / (trial + ".json"), name, i == count - 1)
        stats["abandoned launches"] += count
        return
    assert name == folder.name
    for path in folder.glob("occluded/*/*.json"):
        assert path.parent.name in {"1", "2"} and path.stem in order
        invalid(folder, path, name, True)
        stats["occluded attempts"] += 1
    result = report.process(folder)
    extra = deltas.comparisons(name, result["trials.csv"])
    for rows in extra.values():
        counts = {r["metric"]: r["pairs"] for r in rows}
        for k in (
            "positive",
            "gpu_mw",
            "cpu_us_per_positive",
            "gpu_us_per_positive",
            "end_mib",
            "gross_uj_per_positive",
        ):
            assert counts[k] == PLAN[name]["rounds"]
    result.update(extra)
    tables(folder, result)
    assert [r["trial"] for r in result["trials.csv"]] == order
    for row in result["trials.csv"]:
        assert row["positive"] + row["zero"] + row["unknown"] == row["submits"]
        assert 0.8 <= row["energy_coverage"] <= 1.000001 and row["thermal"] < 2
        stats["launches"] += 1
        stats["submits"] += row["submits"]
        stats["direct mismatches"] += row.get("direct_changed", 0)
        stats["complete stop windows"] += row.get("stops", 0)
        stats["sustained windows"] += row.get("windows", 0)
    for trial, link in zip(result["trials.csv"], result.get("link.csv", [])):
        assert link["early"] + link["within"] + link["late"] == trial["positive"] == link["positive"]
        assert link["matched"] <= link["covered"]
        assert link["callbacks"] == trial["callbacks"]
    for row in result.get("motion.csv", []):
        assert row["error_q16"] <= 1
        stats["verified motion samples"] += row["checked"]


def offscreen(folder, archive, stats):
    m = json.loads((folder / "manifest.json").read_text())
    validate_manifest(m["sources"], archive)
    scene, mode = folder.name.split("-")
    assert scene == m["scene"] and m["load"] == ("saturated" if mode == "saturated" else "fixed")
    sequences = {
        "pairs": work.PAIRED,
        "materials": work.MATERIALS,
        "lookup": work.LOOKUP,
        "direct": work.DIRECT,
        "m4": work.DIRECT,
    }
    assert m["schedule"] == sequences.get(mode, work.FLAT if mode == "flat" else work.SCHEDULE)
    if mode == "m4":
        kit = json.loads((DATA / "paired-kit.json").read_text())
        original = json.loads((DATA / f"{scene}-direct" / "manifest.json").read_text())
        assert m["chip"] == "Apple M4 Pro" and original["chip"] == "Apple M5 Max"
        assert m["shaders"] == original["shaders"] == kit["shaders"]
        portable = m["portable"]
        assert portable["linker"] == archive["lab/link-kit.sh"]
        for key in ("library", "header", "revisions"):
            assert portable[key] == kit[key]
        assert portable["os"] == "26A434"
        for name in kit["sources"]:
            assert archive[name] == kit["sources"][name]
    reconstructed = work.summarize(folder)
    if mode in sequences:
        ref, new = {
            "pairs": ("linear", "opaque"),
            "materials": ("opaque", "batches"),
            "lookup": ("opaque", "lookup"),
            "direct": ("linear", "map"),
            "m4": ("linear", "map"),
        }[mode]
        reconstructed["deltas.csv"] = deltas.costs(folder, ref, new)
        assert all(x["pairs"] == 12 for x in reconstructed["deltas.csv"])
    if mode == "flat":
        for ref in ("lookup", "opaque"):
            for path in ("map", "pair"):
                rows = deltas.costs(folder, ref, path)
                assert rows and all(x["pairs"] == 8 for x in rows)
                reconstructed[f"{ref}-{path}.csv"] = rows
    tables(folder, reconstructed)
    stats["offscreen blocks"] += len(reconstructed["per_block.csv"])


def records(name):
    with (DATA / (name + ".csv")).open() as f:
        return list(csv.DictReader(f))


def pixels(name):
    dims = {
        (800, 3072, 0, 0),
        (987, 1, 1, 0),
        (1440, 900, 0, 0),
        (1531, 961, 1, 0),
        (3024, 1964, 0, 0),
        (1363, 547, 1, 1),
        (1300, 389, 0, 1),
    }
    indexed4 = name.startswith("indexed4")
    lookup = indexed4 or name.startswith(("lookup", "flat"))
    if lookup:
        dims = {(w, h, c, 0) for w, h, c, _ in dims}
    paths = ["lookup"] if lookup else ["compact", "opaque"] + ([] if name == "pixels" else ["batches"])
    if name.startswith("flat"):
        paths = ["map", "pair"]
    if indexed4:
        paths = ["lookup", "map", "pair"]
    expected = set(itertools.product(dims, paths))
    total = 0
    for r in records(name):
        shape = tuple(int(r[k]) for k in ("width", "height", "cards", "changing"))
        expected.remove((shape, r["path"]))
        modern = indexed4 or not lookup
        size = shape[0] * shape[1] * 4 * 18 * (2 if modern else 1)
        assert int(r["metal4"]) == int(modern)
        assert r["mismatches"] == "0" and int(r["bytes_compared"]) == size
        assert int(r["content_bytes"]) > 0
        total += size
    assert not expected
    return total


def contexts(name, modes, trials):
    steps = ["device", "ready", "first", "warm", "released"]
    expected = set(itertools.product(modes, range(1, trials + 1), steps))
    order = []
    for i, r in enumerate(records(name)):
        assert r["step"] == steps[i % len(steps)]
        if i % len(steps) == 0:
            order.append(r["path"])
        expected.remove((r["path"], int(r["trial"]), r["step"]))
        assert int(r["thermal"]) < 2 and int(r["phys"]) > 0
    assert not expected
    return order


def profile(folder, stats):
    manifest = json.loads((folder / "manifest.json").read_text())
    validate_manifest(manifest["files"], source_hashes("114c08c"))
    rows = heap.analyze(folder, indexed=True)
    tables(folder, {"summary.csv": rows})
    assert len(rows) == 8
    for row in rows:
        metal4 = row["case"].split("-")[0].endswith("4")
        assert row["vm_events"] == row["vm_bytes"] == 0
        assert row["heap_events_per_frame"] == (25 if metal4 else 12)
        assert row["heap_bytes_per_frame"] == (2109 if metal4 else 1520)
        with (folder / (row["case"] + ".csv")).open() as f:
            assert all(
                line["next_external_frame"].startswith("(com.apple.") for line in csv.DictReader(f)
            )
        stats["separately profiled submits"] += row["submissions"]


def ledger(name, device):
    rows = records(name)
    assert [r["path"] for r in rows] == ["idle", "linear", "map", "idle", "map", "linear", "idle"]
    for n, r in enumerate(rows, 1):
        assert r["device"] == device and int(r["block"]) == n
        assert r["read_ok"] == "1" and r["task_delta"] == "0"
        assert r["timestamp_sets"] == "1" and r["other_sets"] == "0"
        if r["path"] == "idle":
            assert int(r["passes"]) == 0 and float(r["metal_ms"]) == 0
        else:
            assert int(r["passes"]) == 960 and float(r["metal_ms"]) > 0


def recorded_stops():
    project = json.loads((DATA / "atlas.json").read_text())
    captured = source_hashes("93a34ac")
    assert project["control_revision"].startswith("93a34ac")
    assert project["readback_revision"].startswith("9b3bc26")
    for name, digest in project["control"].items():
        assert captured["floor/" + name] == digest
    kit = json.loads((DATA / "paired-kit.json").read_text())
    assert all(kit[k] == project[k] for k in ("shaders", "library"))
    for group in ("api0", "api1"):
        env = json.loads((DATA / group / "environment.json").read_text())
        assert env["shaders"] == project["shaders"]
        for item in (
            "Metal4.h",
            "Metal4.m",
            "Pack.c",
            "Pack.h",
            "Renderer.h",
            "Renderer.m",
            "scroll.dream",
            "scroll.metal",
        ):
            assert env["source_sha256"]["src/" + item] == captured["src/" + item]
    gaps = []
    cases = list(stop_pixels.windows(gaps))
    offsets = "".join(f"{x}\n" for x in stop_pixels.offset_list(cases))
    assert offsets == (ROOT / "floor/stop-offsets.txt").read_text()
    assert len(cases) == 128 and len(gaps) == 2443
    results = []
    for gpu, other, filename in (("m5", "m4", "stops.csv"), ("m4", "m5", "stops-m4.csv")):
        record = project[gpu]
        assert record["mask"] != project[other]["mask"]
        assert (
            record["native"] == record["capture"] == project[other]["exchange"] == sha(DATA / filename)
        )
        score = stop_pixels.score(DATA / filename, cases)
        assert score["images"] == score["unique_images"] == 85
        assert score["bytes_compared"] == 1500716820 and score["worst_channel"] <= 2
        results.extend(score["transitions"])
    assert project["changed"] == project["total_abs"] == 604 and project["maximum_delta"] == 1
    assert all(a["sha256"] != b["sha256"] for a, b in zip(records("stops"), records("stops-m4")))
    tables(DATA, {"stop-intervals.csv": gaps, "stop-transitions.csv": results})


def diagnostics():
    recorded_stops()
    ledger("task-gpu", "Apple M5 Max")
    ledger("task-gpu-m4", "Apple M4 Pro")
    assert pixels("pixels-final") == pixels("pixels-m4") == 5363830800
    assert (DATA / "pixels-final.csv").read_bytes() == (DATA / "pixels-m4.csv").read_bytes()
    assert pixels("pixels") * 3 == pixels("pixels-final") * 2
    assert pixels("lookup") == pixels("lookup-m4") == 893971800
    assert (DATA / "lookup.csv").read_bytes() == (DATA / "lookup-m4.csv").read_bytes()
    assert pixels("indexed4") == pixels("indexed4-m4") == 6 * 893971800
    assert (DATA / "indexed4.csv").read_bytes() == (DATA / "indexed4-m4.csv").read_bytes()
    assert pixels("flat") == pixels("flat-m4") == 2 * 893971800
    assert (DATA / "flat.csv").read_bytes() == (DATA / "flat-m4.csv").read_bytes()
    contexts(
        "context",
        ["noop", "transfer", "clear", "clear1", "clear4", "opaque", "opaque4", "cached", "compute"],
        3,
    )
    assert contexts("lookup-context", ["opaque", "lookup"], 4) == [
        "opaque",
        "lookup",
        "lookup",
        "opaque",
        "lookup",
        "opaque",
        "opaque",
        "lookup",
    ]
    for stem in ("direct-context", "direct-context-m4"):
        result = queue_memory.read(DATA / (stem + ".csv"))
        assert len(result) == 30 and all(r["pairs"] == 4 for r in result)
        tables(DATA, {stem + "-deltas.csv": result})
    shape = {}
    for label in ("lookup", "flat"):
        expected = set(itertools.product([1440, 1531, 3024, 8192], [0, 1], range(1, 5)))
        for r in records(label + "-prepare"):
            width, cards = int(r["width"]), int(r["cards"])
            expected.remove((width, cards, int(r["trial"])))
            assert int(r["count"]) == 21 and float(r["cpu_us"]) > 0 and float(r["wall_us"]) > 0
            entries = (width + 31) // 32 * 3072 if label == "flat" else 0
            assert 0 < int(r["line_tables"]) <= 3072 and 0 < int(r["words"]) <= 2**21
            geometry = (r["line_tables"], r["words"])
            assert shape.setdefault((width, cards), geometry) == geometry
            assert int(r["bytes"]) == 4 * entries + 45640 + 2 * int(r["words"])
        assert not expected
    for build in ("prior", "current", "palette"):
        expected = set(
            itertools.product([1440, 3024, 8192], [0, 1], ["linear", "opaque", "compact"], range(1, 5))
        )
        for r in records("prepared-" + build):
            key = (int(r["width"]), int(r["cards"]), r["path"], int(r["trial"]))
            expected.remove(key)
            assert int(r["count"]) == 101 and float(r["cpu_us"]) > 0 and float(r["wall_us"]) > 0
            if build == "palette":
                assert int(r["recolors"]) == (101 if key[1] == 0 else int(key[3] == 1)) * (
                    key[2] == "opaque"
                )
        assert not expected


def verify():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    stats = Counter()
    folders = {f.name for f in DATA.iterdir() if f.is_dir() and f.name != "sources"}
    for revision, names in SOURCES.items():
        archive = source_hashes(revision)
        for name in names.split():
            folders.remove(name)
            directory = DATA / name
            if (directory / "manifest.json").exists():
                offscreen(directory, archive, stats)
            else:
                display(directory, archive, stats)
    folders.remove("heap-map")
    profile(DATA / "heap-map", stats)
    assert not folders
    diagnostics()
    for key, count in stats.items():
        print(f"{key}  {count}")
    print("All recorded sources, schedules, traces, derived tables and standalone diagnostics agree.")


if __name__ == "__main__":
    verify()
