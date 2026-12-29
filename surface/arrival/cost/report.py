"""Verify archive contents without running any code from the results directories."""

from __future__ import annotations
import argparse, csv, gzip, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.cost import package, actions
from surface.relay.paired import report as old
from surface.relay.packets import ROOT, encode, simple, script
from surface.center import report as core
from surface.replica import diagnose
from surface.tile.search import sha, digest


def sources(folder, meta):
    files = package.files(False)
    manifest = folder / "KIT.sha256"
    hashes = old.manifest(manifest)
    assert set(hashes) == set(package.SOURCES) | set(files)
    previous = old.manifest(ROOT / "surface/relay/paired/m5/KIT.sha256")
    for name, key in hashes.items():
        if name in files:
            assert key == digest(files[name]), name
        else:
            assert name.startswith("build/tile/") and key == previous[name], name
    linked = meta["source"]
    assert set(linked) == set(old.suite.FILES) and all(
        len(bytes.fromhex(x)) == 32 for x in linked.values()
    )
    assert linked["KIT.sha256"] == sha(manifest)
    assert linked["build/paired/scroll.metallib"] == hashes["build/tile/scroll.metallib"]
    with TemporaryDirectory() as d:
        source = ROOT / "surface/center/bench.m"
        for i, change in enumerate(
            (
                ROOT / "surface/relay/bench.patch",
                package.prior.HERE / "bench.patch",
                package.HERE / "client.patch",
            )
        ):
            new = Path(d) / f"{i}.m"
            package.prior.modify(new, source, change)
            source = new
        assert sha(source) == linked["build/paired/bench.m"]
    return files


def installs(folder, block, k, tape):
    """One row per intended curve, measured at the end of the transaction flush."""
    key = f"{k}-{block}"
    meta = json.loads((folder / (key + ".json")).read_text())
    with gzip.open(folder / (key + ".csv.gz"), "rt") as f:
        samples = list(csv.DictReader(f))
    with gzip.open(folder / ("events-" + key + ".csv.gz"), "rt") as f:
        receipts = list(csv.DictReader(f))
    zero = meta["ticks"] / meta["rate"] - tape[1][0][0] / 120
    for row, (tick, _, source, action) in zip(samples, tape[1]):
        if action != 2:
            continue
        ident = source[0]
        event = receipts[ident - 1]
        delivery = zero + int(event["due_us"]) / 1.0e6
        target = zero + tick / 120
        returned = float(event["returned"] if k == "R" else row["layer"])
        assert returned <= float(row["composition"]) and int(event["id"]) == ident
        yield dict(
            block=block,
            arm=k,
            tick=tick,
            packet=ident,
            offered_us=(target - delivery) * 1.0e6,
            delay_us=(float(event["arrive"]) - delivery) * 1.0e6,
            released_us=(target - returned) * 1.0e6,
            before=int(returned < target),
            finished_us=(float(row["ca_end"]) - target) * 1.0e6,
        )


def overruns(folder, tape, trial):
    """Identify which part of each actual local request consumed the period."""
    arm, b = trial["arm"], trial["block"]
    key = f"{arm}-{b}"
    meta = json.loads((folder / (key + ".json")).read_text())
    anchor = meta["ticks"] / meta["rate"]
    prev = 0.0
    counts = 0
    with gzip.open(folder / (key + ".csv.gz"), "rt") as f:
        for rec, (tick, _, pkt, expected) in zip(csv.DictReader(f), tape[1]):
            v = {k: float(t) for k, t in rec.items()}
            date = anchor + v["due"]
            where = diagnose.crossing(v, prev, date + 1 / 120)
            prev = v["returned"]
            if where is None:
                continue
            counts += 1
            kind = "contact" if not pkt[3] & 1 else {0: "animation", 1: "coast", 2: "install"}[expected]
            yield dict(
                arm=arm,
                block=b,
                tick=tick,
                packet=pkt[0],
                movement=kind,
                stage=where,
                arrival_ms=(v["arrive"] - date) * 1000,
                host_end_ms=(v["composition"] - date) * 1000,
                first_start_ms=((v["app_start"] or v["ca_start"]) - date) * 1000,
                after_host_ms=max(0.0, v["ca_start"] - v["composition"]) * 1000,
                compositor_ms=(v["ca_end"] - v["ca_start"]) * 1000,
                end_ms=(v["ca_end"] - date) * 1000,
            )
    assert counts == trial["past_period"]


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    files = sources(folder, meta)
    tapes = package.inputs()
    packets = script("continuous")
    assert set(tapes) == set("SBJR")
    assert meta["positions"] == {k: digest(encode(v)) for k, v in tapes.items()}
    assert all(files[f"input-{k}.txt"] == encode(t) for k, t in tapes.items())
    assert not meta["meter_status"] and sha(folder / "energy.csv") == meta["meter_sha256"]
    positions = {k: simple(t) for k, t in tapes.items()}
    assert all(p == positions["S"] for p in positions.values())
    raw = core.meter(folder)
    rows, log = [], []
    last = 0
    # Reuse the archived schedule, image checks and paired estimators.
    # Change the four labels together for this invocation only.
    with patch.object(old.suite, "ARMS", "SBJR"):
        assert meta["order"] == [list(s) for s in old.suite.schedule()]
        images = old.suite.verify_images(folder, tapes)
        assert images == meta["images"]
        assert all(images[k]["sha256"] == images["B"]["sha256"] for k in "JR")
        for i, (b, k, phase) in enumerate(old.suite.schedule(), 1):
            row, last = core.trial(folder, i, b, k, phase, positions, raw, images, last, phases=8)
            row.update(actions.mutations(folder, b, k, tapes[k], packets))
            rows.append(row)
            if k in "JR":
                curves = list(installs(folder, b, k, tapes[k]))
                assert len(curves) == 25 and sum(r["before"] for r in curves) == row["curves_before"]
                log.extend(curves)
        tables = core.tables(rows, old.suite)
        joint = list(old.compare(rows))
    assert len(log) == 400
    additions = {
        "joint.csv": joint,
        "install.csv": log,
        "late.csv": [diagnose.count(folder, r) for r in rows],
        "overruns.csv": [v for t in rows for v in overruns(folder, tapes[t["arm"]], t)],
    }
    with TemporaryDirectory() as d:
        for k, values in {**tables, **additions}.items():
            path = Path(d) / k
            core.write_table(path, values)
            if write and k in additions:
                (folder / k).write_bytes(path.read_bytes())
            else:
                assert (folder / k).read_bytes() == path.read_bytes(), k
    print(
        meta["machine"],
        meta["os"],
        len(rows),
        "trials",
        sum(r["events"] for r in rows),
        "deliveries",
        sum(r["frames"] for r in rows),
        "images",
        sum(r["frames"] + r["app_draws"] for r in rows),
        "command spans",
    )
    for k in "JR":
        print(
            k,
            sum(r["curves_before"] for r in rows if r["arm"] == k),
            "of 200 curves flushed before sample",
        )
    for r in joint:
        if r["target"] == "R":
            print(
                r["reference"],
                "to R",
                r["four"],
                "simultaneous reductions, power check",
                r["consistent"],
            )
    return meta["source"]["KIT.sha256"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    hashes = [
        verify(f.resolve(), args.write)
        for f in args.folders or (package.HERE / "m4", package.HERE / "m5")
    ]
    assert len(set(hashes)) == 1
