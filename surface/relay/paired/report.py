"""Verify whole replays, compare matched trials, and count late stages."""

from __future__ import annotations
import argparse
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.relay.paired import package, shared
from surface.relay.packets import ROOT, HERE, encode, simple
from surface.replica import diagnose
from surface.center import report as core
from surface.tile.search import sha, digest

# The portable module imports its standalone helpers by name. Use only the
# checkout's own functions for the archive, never modules from the results.
prior = sys.modules.get("shared")
try:
    sys.modules["shared"] = shared
    from surface.relay.paired import suite
finally:
    if prior is None:
        del sys.modules["shared"]
    else:
        sys.modules["shared"] = prior


def manifest(p):
    lines = p.read_text().splitlines()
    result = {k: v for v, k in (r.split("  ", 1) for r in lines)}
    assert len(result) == len(lines)
    assert all(len(bytes.fromhex(v)) == 32 for v in result.values())
    return result


def check_sources(folder, meta):
    files = package.files(False)
    kit = folder / "KIT.sha256"
    recorded = manifest(kit)
    assert set(recorded) == set(package.SOURCES) | set(files)
    for k, b in files.items():
        assert recorded[k] == digest(b), k
    previous = manifest(ROOT / "surface/replica/m5/KIT.sha256")
    for k in sorted(set(recorded) - set(files)):
        assert k.startswith("build/tile/") and recorded[k] == previous[k], k
    hashes = meta["source"]
    assert set(hashes) == set(suite.FILES) and all(len(bytes.fromhex(x)) == 32 for x in hashes.values())
    assert hashes["KIT.sha256"] == sha(kit)
    assert hashes["build/paired/scroll.metallib"] == recorded["build/tile/scroll.metallib"]
    with TemporaryDirectory() as d:
        q = Path(d)
        package.modify(q / "base.m", ROOT / "surface/center/bench.m", HERE / "bench.patch")
        package.modify(q / "bench.m", q / "base.m", package.HERE / "bench.patch")
        assert hashes["build/paired/bench.m"] == sha(q / "bench.m")
    return files


def compare(rows):
    groups = {k: [r for r in rows if r["arm"] == k] for k in suite.ARMS}
    for ref, target in combinations(groups, 2):
        a, b = groups[ref], groups[target]
        assert [r["block"] for r in a] == [r["block"] for r in b] == list(range(1, 9))
        d = [y["gpu_mw"] - x["gpu_mw"] for x, y in zip(a, b)]
        by_order = [
            [v for v, x, y in zip(d, a, b) if (x["index"] < y["index"]) == before]
            for before in (True, False)
        ]
        assert all(len(t) == 4 for t in by_order)

        def pooled(blocks):
            return sum(r["gpu_mj"] for r in blocks) / sum(r["seconds"] for r in blocks)

        def joint(metrics):
            return sum(all(y[k] < x[k] for k in metrics) for x, y in zip(a, b))

        spent = sum(y["gpu_mj"] < x["gpu_mj"] for x, y in zip(a, b))
        power = pooled(b) - pooled(a)
        yield dict(
            reference=ref,
            target=target,
            blocks=len(a),
            four=joint(diagnose.METRICS),
            five=joint((*diagnose.METRICS, "process_mj")),
            lower_energy=spent,
            median_mw=median(d),
            reference_first_mw=median(by_order[0]),
            target_first_mw=median(by_order[1]),
            pooled_mw=power,
            consistent=int(spent >= 7 and power < 0 and max(map(median, by_order)) < 0),
            lower_updates=sum(t["updates"] < s["updates"] for s, t in zip(a, b)),
            update_p99_pct=median(
                100 * (t["layer_update_p99_us"] - s["layer_update_p99_us"]) / s["layer_update_p99_us"]
                for s, t in zip(a, b)
            ),
        )


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Use assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    files = check_sources(folder, meta)
    tapes = package.inputs()
    assert meta["order"] == [list(s) for s in suite.schedule()]
    assert meta["positions"] == {k: digest(encode(v)) for k, v in tapes.items()}
    assert all(files[f"input-{k}.txt"] == encode(t) for k, t in tapes.items())
    assert not meta["meter_status"] and sha(folder / "energy.csv") == meta["meter_sha256"]
    images = suite.verify_images(folder, tapes)
    assert images == meta["images"]
    assert all(images[k]["sha256"] == images["B"]["sha256"] for k in "HJ")
    positions = {k: simple(t) for k, t in tapes.items()}
    raw = core.meter(folder)
    rows = []
    last = 0
    for i, (b, k, phase) in enumerate(suite.schedule(), 1):
        row, last = core.trial(folder, i, b, k, phase, positions, raw, images, last, phases=8)
        row.update(suite.mutations(folder, b, k, tapes[k]))
        rows.append(row)
    tables = core.tables(rows, suite)
    additions = {
        "joint.csv": list(compare(rows)),
        "late.csv": [diagnose.count(folder, r) for r in rows],
    }
    with TemporaryDirectory() as d:
        for k, items in {**tables, **additions}.items():
            temp = Path(d) / k
            core.write_table(temp, items)
            if write and k in additions:
                (folder / k).write_bytes(temp.read_bytes())
            else:
                assert (folder / k).read_bytes() == temp.read_bytes(), k
    print(
        meta["machine"],
        meta["os"],
        len(rows),
        "replays",
        sum(r["frames"] for r in rows),
        "compositions",
        sum(r["frames"] + r["app_draws"] for r in rows),
        "command spans",
        round(sum(r["seconds"] for r in rows), 3),
        "seconds",
    )
    for row in additions["joint.csv"]:
        if row["target"] == "J":
            print(row)
    return meta["source"]["KIT.sha256"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    keys = [
        verify(f.resolve(), args.write)
        for f in args.folders or [package.HERE / "m4", package.HERE / "m5"]
    ]
    assert len(set(keys)) == 1
