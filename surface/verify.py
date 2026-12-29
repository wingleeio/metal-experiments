#!/usr/bin/env python3
"""Recompute published comparisons from the traces. No GPU or network needed."""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from surface import bench, report
from surface.cache import report as offscreen
from surface.compact import report as compact, load as throughput
from surface.wake import sweep
from surface.stop import pair, positions
from surface.paint import stalls, contact
from surface.placement import paired as placement
import recorded
from score import sha
from analyze import write_table

DATA = HERE / "data"
PRIMARY = ("contact0", "contact1", "clock0", "clock1", "mixed1", "idle0")
TIMING = ("clock0", "clock1", "contact0", "contact1")


def read_csv(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


LOCKS = {
    "5975f6e": "4a181be7e7a7f79171ef4e695703ccb64b3776efb1c6b60b0e2ec2a91965c9c2",
    "c85bbeb": "b02cf6a9beb60aff043d933e1f535d0123549c8a99905cc85b2d4242e5510e34",
    "085e65c": "34ac19d3ba8ce24fbaa6b50b4924a8469bdc64de8a2520062721b8c770a212a1",
}
STOPS = ("contact1", "contact0", "clock1", "clock0", "mixed1")


def baseline(temp, rev="c85bbeb"):
    snapshot = DATA / "sources" / (rev + ".tar.gz")
    assert sha(snapshot) == LOCKS[rev]
    files = {}
    with tarfile.open(snapshot) as source:
        for item in source:
            if item.isdir():
                continue
            path = Path(item.name)
            assert (
                item.isfile()
                and item.size < 2**22
                and not path.is_absolute()
                and ".." not in path.parts
            )
            assert item.name not in files
            data = source.extractfile(item).read()
            files[item.name] = hashlib.sha256(data).hexdigest()
            if item.name == "src/main.m":
                (temp / "base.m").write_bytes(data)
    for key in ("lab/energy.m", "lab/fixtures/continuous.csv", "lab/fixtures/mixed.csv"):
        assert files[key] == sha(ROOT / key), key
    return {k: v for k, v in files.items() if k.startswith("src/")}


def patched(base, diff, destination):
    # Only reconstruct the source as data. Never build or run archived code.
    with diff.open("rb") as stream:
        subprocess.run(["patch", "-s", "-o", destination, base], stdin=stream, check=True)
    return destination


def tables(folder, results, temp):
    for name, rows in results.items():
        dest = temp / name
        write_table(dest, rows)
        assert dest.read_bytes() == (folder / name).read_bytes(), folder / name


def check_group(root, names, source, expected, temp, counts, *, changing=False):
    identities = set()
    for name in names:
        folder = root / name
        meta = json.loads((folder / "environment.json").read_text())
        plan = expected(name)
        plan["order"] = list(plan["cases"])
        assert meta["plan"] == plan and meta["suite"] == name.rstrip("01"), folder
        assert meta["source_sha256"] == source, folder
        assert not (folder / "occluded").exists()
        assert all("asleep 0" in s for s in meta["display"] if " maxHz " in s)
        identities.add((meta["executable"], meta["shaders"], meta["meter_sha256"]))
        failed_run = changing and name == "contact1"
        assert (folder / "interruption.json").exists() == failed_run
        results = contact.reconstruct(folder) if changing else report.reconstruct(folder)
        tables(folder, results, temp)
        rows = results["trials.csv"]
        scheduled = plan["rounds"] * len(plan["cases"])
        if failed_run:
            assert scheduled == 16 and len(rows) == 9
            counts["interrupted"] += 1
            counts["not_started"] += 6
        else:
            assert len(rows) == scheduled
        if changing:
            counts["gesture_stalls"] += len(results["stalls.csv"])
            counts["direct_stalls"] += sum(r["sustained"] for r in results["stalls.csv"])
        counts["launches"] += len(rows)
        for r in rows:
            assert (
                r["energy_coverage"] >= 0.8
                and r["submitted"] == r["positive"] + r["zero"] + r["unknown"]
            )
            assert r["callbacks"] == r["submitted"] + r["skipped"] + r["clean_callbacks"]
            if r["feedback"] == "edge":
                assert not r["gpu_commands"] and r["gpu_us_each"] is None and r["cache_gpu_us"] > 0
            elif r["submitted"]:
                assert r["gpu_us_each"] > 0 and r["gpu_commands"] == r["submitted"]
            if meta["suite"] == "idle":
                assert not r["submitted"] and not r["callbacks"] and not r["last_failed"]
            for field in (
                "positive",
                "zero",
                "unknown",
                "submitted",
                "legs",
                "stops",
                "windows",
                "turns",
            ):
                counts[field] += r.get(field, 0)
    assert len(identities) == 1
    return identities.pop()


def check_images(machine, counts):
    rows = read_csv(DATA / f"pixels-{machine}.csv")
    assert len({(r["width"], r["height"], r["q16"]) for r in rows}) == len(rows) == 255
    required = set(map(int, (ROOT / "floor/stop-offsets.txt").read_text().splitlines()))
    assert len(required) == 85
    for w in (1440, 1531):
        assert required <= {int(r["q16"]) for r in rows if int(r["width"]) == w}
    total = 0
    for r in rows:
        assert int(r["bytes"]) == int(r["width"]) * int(r["height"]) * 4
        assert 0 <= int(r["max_error"]) <= int(int(r["q16"]) % 65536 != 0)
        assert not int(r["edge_error"])
        # The denominator is the squared difference between adjacent rows.
        # A one-row solid crop has no contrast from which to infer a shift.
        if int(r["height"]) > 1:
            den = int(r["energy"])
            assert den > 0
            assert abs(int(r["projection"]) / den - (int(r["q16"]) % 65536) / 65536) < 0.004
        total += int(r["bytes"])
    assert total == 1626977928
    counts["surface_image_bytes"] += total


def cache(machine, temp, counts, archived):
    data = HERE / "cache/data"
    pixels = read_csv(data / f"pixels-{machine}.csv")
    assert {(int(t["width"]), t["code"]) for t in pixels} == {
        (w, c) for w in (1440, 1531) for c in "MWTSP"
    }
    assert len(pixels) == 10
    for t in pixels:
        assert int(t["checked_bytes"]) == int(t["width"]) * int(t["height"]) * 4 * 15 * 2
        assert not int(t["integer_max"]) and 0 <= int(t["max_error"]) <= int(t["code"] != "M")
        assert 0 <= int(t["changed_bytes"]) <= int(t["checked_bytes"])
        counts["cache_image_bytes"] += int(t["checked_bytes"])
    envs = []
    for name in ("list", "cards"):
        folder = data / machine / name
        env = json.loads((folder / "environment.json").read_text())
        envs.append(env)
        assert env["scene"] == name and env["motion"] == "fractional"
        assert machine.upper() in env["machine"]
        for f, digest in env["sha256"].items():
            if f.startswith("build/"):
                assert len(bytes.fromhex(digest)) == 32
            elif f.startswith("src/"):
                assert archived[f] == digest, f
            else:
                assert (ROOT / f).resolve().is_relative_to(ROOT)
                assert sha(ROOT / f) == digest, f
        results = offscreen.reconstruct(folder)
        tables(folder, results, temp)
        counts["offscreen_passes"] += sum(t["passes"] for t in results["per_block.csv"])
    assert envs[0]["sha256"] == envs[1]["sha256"]
    return envs[0]["sha256"]


def verify():
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    counts = Counter()
    with TemporaryDirectory() as d:
        temp = Path(d)
        source = baseline(temp)
        timing = patched(temp / "base.m", HERE / "wake/schedules.patch", temp / "wake.m")
        main = check_group(
            DATA,
            PRIMARY,
            source,
            lambda n: bench.plan(n[:-1], int(n[-1]), n.endswith("1")),
            temp,
            counts,
        )
        wake = check_group(
            HERE / "wake/data",
            TIMING,
            source,
            lambda n: sweep.candidates(n[:-1], int(n[-1]), n.endswith("1"), source=timing),
            temp,
            counts,
        )
        assert main[0] != wake[0] and main[1:] == wake[1:]
        for m in ("m4", "m5"):
            check_images(m, counts)
        a, b = (cache(m, temp, counts, source) for m in ("m4", "m5"))
        assert a["build/scroll.metallib"] == main[1]
        assert all(
            a[f] == b[f] for f in ("build/cache.metallib", "build/scroll.metallib", "build/libscroll.a")
        )
        next_source = baseline(temp, "085e65c")
        window = patched(temp / "base.m", HERE / "cache/window.patch", temp / "full.m")
        stop = check_group(
            HERE / "stop/data",
            STOPS,
            next_source,
            lambda n: pair.plan(
                n[:-1], int(n[-1]), n.endswith("1"), source=window, shader=a["build/cache.metallib"]
            ),
            temp,
            counts,
        )
        assert stop[1:] == main[1:] and stop[0] not in (main[0], wake[0])
        for name in ("contact1", "contact0"):
            folder = HERE / "stop/data"
            expected = positions.offsets(positions.sequences(name))
            assert (
                list(map(int, (folder / (name + "-offsets.txt")).read_text().splitlines())) == expected
            )
            for machine in ("m4", "m5"):
                prefix = name + "-" + machine
                result = positions.summarize(name, folder / (prefix + ".csv"))
                tables(folder, {prefix + "-" + k: v for k, v in result.items()}, temp)
                counts["uniforms"] += len(expected)
                for item in result["images.csv"]:
                    counts["readback_transitions"] += item["transitions"]
                    assert item["changed"] + item["equal"] == item["transitions"]
                    assert item["tails"] == 16
        current = baseline(temp, "5975f6e")
        identities = []
        for suite, name, plan in (
            ("paint", "clock", stalls.plan),
            ("placement", "contact", placement.design),
        ):
            start = HERE / suite / "data"
            identities.append(check_group(start, [name], current, lambda _: plan(), temp, counts))
            folder = start / name
            results = report.reconstruct(folder)
            if suite == "paint":
                supplemental = stalls.supplemental(folder, results)
                supplemental["change.csv"] = contact.comparisons(results["trials.csv"])
                counts["stall_windows"] += sum(r["stall"] > 0 for r in supplemental["spans.csv"])
            else:
                supplemental = {"contrasts.csv": placement.contrasts(results["trials.csv"])}
            tables(folder, supplemental, temp)
        assert identities[0] == identities[1]
        location = HERE / "paint/data"
        names = ["contact0", "contact1"]
        actual = check_group(
            location, names, current, lambda n: contact.design(int(n[-1])), temp, counts, changing=True
        )
        assert actual == identities[0]
        assert identities[0][2] == stop[2]
        # One end-to-end launcher run preceded the interrupted trial.
        # Its five complete replays have their own meters and input hash.
        folder = HERE / "baseline/data/cards"
        meta = json.loads((folder / "environment.json").read_text())
        assert (meta["executable"], meta["shaders"]) == actual[:2]
        run = recorded.reconstruct(folder)
        tables(folder, run, temp)
        for r in run["results.csv"]:
            m = json.loads((folder / (r["trial"] + ".json")).read_text())
            assert m["meter_sha256"] == actual[2]
            counts["launches"] += 1
            counts.update({field: r[field] for field in ("positive", "zero", "unknown")})
            counts.update(
                turns=r["first_correct"],
                windows=4,
                legs=r["tails"],
                stops=r["exact"],
                submitted=r["reported"],
            )
        cases = recorded.ORDER[:-1]
        sequences = list(positions.extract(folder, cases, True))
        expected = positions.offsets(sequences)
        assert list(map(int, (folder / "offsets.txt").read_text().splitlines())) == expected
        data = positions.images(sequences, folder / "pixels-m5.csv", cases, 1531, 961, [])
        tables(folder, data, temp)
        counts["uniforms"] += len(expected)
        for r in data["images.csv"]:
            assert r["tails"] == 4 and r["changed"] + r["equal"] == r["transitions"]
            counts["readback_transitions"] += r["transitions"]
        for machine in ("m4", "m5"):
            rows = read_csv(HERE / f"paint/pixels-{machine}.csv")
            assert [(int(t["width"]), int(t["height"])) for t in rows] == [
                (800, 127),
                (1440, 900),
                (1531, 961),
            ]
            for t in rows:
                assert (int(t["generations"]), int(t["positions"]), int(t["slot_bytes"])) == (
                    12,
                    8,
                    1024,
                )
                assert int(t["map_bytes"]) + 5 * 1024 <= int(t["resource_bytes"])
                size = int(t["width"]) * int(t["height"]) * 4
                assert 0 < int(t["changed_bytes"]) <= 11 * size
                assert int(t["compared_bytes"]) == size * 12 * 8 * 2
                counts["repaint_bytes"] += int(t["compared_bytes"])
    # These are offscreen controls. Never include them in the number of
    # windowed processes, displayed frames or missed updates.
    saved = HERE / "compact/data"
    for key, value in compact.verify(saved).items():
        counts["compact_" + key] += value
    for key, value in throughput.verify(HERE / "compact/throughput", saved).items():
        counts["throughput_" + key] += value
    return counts


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True))
