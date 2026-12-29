"""Audit compact-page measurements against freshly recreated code, clocks and actions."""

from __future__ import annotations
import argparse, csv, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.cost import actions, package
from surface.arrival.narrow import timing
from surface.relay.paired import report as old
from surface.relay.packets import ROOT, encode, simple, script
from surface.center import report as core
from surface.bands.run import quality, layout
from surface.replica import diagnose
from surface.tile.search import sha, digest


def check_sources(folder, meta, tag):
    files = timing.files(tag, False)
    path = folder / "KIT.sha256"
    recorded = old.manifest(path)
    assert set(recorded) == set(files) | set(package.SOURCES)
    pinned = old.manifest(ROOT / "surface/relay/paired/m5/KIT.sha256")
    for k, v in recorded.items():
        if k in files:
            assert v == digest(files[k]), k
        else:
            assert k.startswith("build/tile/") and v == pinned[k]
    source = meta["source"]
    assert set(source) == set(old.suite.FILES) and all(
        len(bytes.fromhex(s)) == 32 for s in source.values()
    )
    assert source["KIT.sha256"] == sha(path)
    assert source["build/paired/scroll.metallib"] == recorded["build/tile/scroll.metallib"]
    with TemporaryDirectory() as tmp:
        original = ROOT / "surface/center/bench.m"
        for i, change in enumerate(
            [
                ROOT / "surface/relay/bench.patch",
                package.prior.HERE / "bench.patch",
                package.HERE / "client.patch",
                timing.HERE / "timing.patch",
            ]
        ):
            revised = Path(tmp) / f"{i}.m"
            package.prior.modify(revised, original, change)
            original = revised
        assert source["build/paired/bench.m"] == sha(original)
    return files


def image_check(folder, tapes, tag):
    data = {}
    out = {}
    for k, tape in tapes.items():
        path = folder / f"{k}.images.csv"
        with path.open() as f:
            data[k] = list(csv.DictReader(f))
        pos = simple(tape)[1]
        r = quality(data[k], data["S"], pos, 1531, 961)
        assert r["max_error"] <= 1
        if k != "S":
            n = int(tag[0]) if k == "N" else 0
            r.update(layout(path.with_suffix(".layout").read_text().strip(), 1531, n))
            assert r["regions"] == n
            match = quality(data[k], data["B"], pos, 1531, 961)
            assert not match["stuck"] and not match["reverse"]
            assert k == "N" or not match["hash_differences"]
            r.update(vs_cache=match["hash_differences"], cache_spread=match["max_pair_px"])
        r["sha256"] = sha(path)
        out[k] = r
    assert out["N"]["bytes"] < out["R"]["bytes"]
    return out


def receipts(folder, b, k, tape, packets):
    if k != "N":
        return actions.mutations(folder, b, k, tape, packets)
    # Run the original on-receipt checker unmodified, after the N arm
    # identity, all file hashes and command spans have been validated.
    with TemporaryDirectory() as d:
        for base, suffix in [("", ".json"), ("", ".csv.gz"), ("events-", ".csv.gz")]:
            raw = (folder / f"{base}N-{b}{suffix}").read_bytes()
            (Path(d) / f"{base}R-{b}{suffix}").write_bytes(raw)
        return actions.mutations(Path(d), b, "R", tape, packets)


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    tag = (folder / "layout.txt").read_text().strip()
    meta = json.loads((folder / "environment.json").read_text())
    files = check_sources(folder, meta, tag)
    base = package.inputs()
    tapes = {k: base[k if k != "N" else "R"] for k in "SBRN"}
    assert meta["positions"] == {k: digest(encode(v)) for k, v in tapes.items()}
    assert all(files[f"input-{k}.txt"] == encode(t) for k, t in tapes.items())
    images = image_check(folder, tapes, tag)
    assert images == meta["images"]
    assert not meta["meter_status"] and sha(folder / "energy.csv") == meta["meter_sha256"]
    positions = {k: simple(t) for k, t in tapes.items()}
    assert all(p == positions["S"] for p in positions.values())
    packets = script("continuous")
    raw = core.meter(folder)
    last = 0
    rows = []
    with patch.object(old.suite, "ARMS", "SBRN"):
        assert meta["order"] == [list(s) for s in old.suite.schedule()]
        for i, (b, k, phase) in enumerate(old.suite.schedule(), 1):
            row, last = core.trial(folder, i, b, k, phase, positions, raw, images, last, phases=8)
            row.update(receipts(folder, b, k, tapes[k], packets))
            rows.append(row)
        tables = core.tables(rows, old.suite)
        joint = list(old.compare(rows))
    extra = {"joint.csv": joint, "late.csv": [diagnose.count(folder, r) for r in rows]}
    with TemporaryDirectory() as tmp:
        for name, items in {**tables, **extra}.items():
            path = Path(tmp) / name
            core.write_table(path, items)
            if write and name in extra:
                (folder / name).write_bytes(path.read_bytes())
            else:
                assert (folder / name).read_bytes() == path.read_bytes(), name
    print(
        meta["machine"],
        meta["os"],
        tag,
        len(rows),
        "replays",
        images["N"]["vs_cache"],
        "different fractions",
    )
    for r in joint:
        if r["target"] == "N":
            print(r["reference"], "to N", r["four"], "joint savings, power check", r["consistent"])
    return meta["source"]["KIT.sha256"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    for folder in args.folders or [timing.HERE / "cost-m4", timing.HERE / "cost-m5"]:
        verify(folder.resolve(), args.write)
