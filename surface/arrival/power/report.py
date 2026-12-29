"""Reconstruct every receipt, command, counter interval and balanced comparison."""

from __future__ import annotations
import argparse, csv, gzip, json, sys
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.power import package
from surface.relay.paired import report as paired
from surface.balance import report as stats
from surface.relay.packets import ROOT, script
from surface.tile.search import sha, digest

HERE = package.HERE
ADDITIONAL = ("events", "contacts", "callbacks", "flushed_before", "flushed_1ms")


def schedule(seed=package.SEED):
    with patch.object(stats.run, "Random", lambda unused: Random(seed)):
        return [v.replace("J", "R").replace("j", "r") for v in stats.run.order()]


def read(folder, reference=None, guarded=None):
    kit = guarded or package
    meta = json.loads((folder / "environment.json").read_text())
    manifest = folder / "KIT.sha256"
    inputs = kit.files(False)
    recorded = paired.manifest(manifest)
    assert set(recorded) == set(package.cost.SOURCES) | set(inputs)
    source = meta["source"]
    assert set(source) == set(kit.FILES) and all(len(bytes.fromhex(v)) == 32 for v in source.values())
    assert sha(manifest) == source["KIT.sha256"]
    refs = [reference] if reference else [package.cost.HERE / "m4", package.cost.HERE / "m5"]
    refpath = None
    for candidate in refs:
        path = candidate / "environment.json"
        if not path.is_file():
            continue
        prior = json.loads(path.read_text())
        if prior["machine"] == meta["machine"] and prior["os"] == meta["os"]:
            refpath = candidate
            break
    if refpath is None:
        raise ValueError("Supply --reference with verified event-cost results for this chip and OS.")
    if reference:
        from surface.arrival.cost import report as controls

        controls.verify(reference)
    old = paired.manifest(refpath / "KIT.sha256")
    ref = json.loads((refpath / "environment.json").read_text())
    assert ref["os"] == meta["os"]
    for k, v in recorded.items():
        if k in inputs:
            assert digest(inputs[k]) == v, k
        else:
            assert k.startswith("build/tile/") and old[k] == v
    assert source["build/paired/scroll.metallib"] == old["build/tile/scroll.metallib"]
    if guarded:
        guarded.verify_sources(source)
    else:
        assert source["build/paired/bench.m"] == ref["source"]["build/paired/bench.m"]
        with TemporaryDirectory() as d:
            base = Path(d) / "base.m"
            client = Path(d) / "client.m"
            package.cost.prior.modify(
                base, ROOT / "surface/switch/client.m", ROOT / "surface/balance/client.patch"
            )
            package.cost.prior.modify(client, base, HERE / "client.patch")
            assert sha(client) == source["build/paired/client.m"]
    assert set(meta["sha256"]) == {
        "energy.csv",
        "frames.csv.gz",
        "events.csv.gz",
        "slices.json.gz",
        "audit-S.csv.gz",
        "audit-R.csv.gz",
    }
    assert all(sha(folder / k) == v for k, v in meta["sha256"].items())
    assert meta["order"] == schedule(kit.SEED)[: 64 if meta["probe"] else 1024]
    assert meta["quiet"] == stats.run.QUIET and meta["gap"] == stats.run.GAP
    assert set(meta["clients"]) == set("SsRr")
    tapes = {}
    parts = [[] for i in range(64)]
    targets = {}
    for arm in "SR":
        file = f"input-{arm}.txt"
        assert (folder / file).read_bytes() == inputs[file]
        if arm == "S" or not guarded:
            assert sha(folder / file) == ref["positions"][arm]
        else:
            # G changes five layer actions. The input and Q16 samples
            # must still match every previous on-receipt request.
            prior = package.files(False)[file]
            assert digest(prior) == ref["positions"][arm]

            def strip_action(data):
                return [row.rsplit(b" ", 1)[0] for row in data.splitlines()]

            assert strip_action(inputs[file]) == strip_action(prior)
        with (refpath / f"{arm}.images.csv").open() as f:
            pixels = list(csv.DictReader(f))
        assert sha(refpath / f"{arm}.images.csv") == ref["images"][arm]["sha256"]
        expected = "".join(f"{r['i']},{r['q16']},{r['sha256']}\n" for r in pixels).encode() * 2
        assert gzip.decompress((folder / f"audit-{arm}.csv.gz").read_bytes()) == expected
        for k in (arm, arm.lower()):
            x = meta["clients"][k]
            assert x["arm"] == arm and x["rate"] > 0 and x["count"] == 1215 and x["regions"] == 0
            assert x["bytes"] == json.loads((refpath / f"{arm}-1.json").read_text())["storage"]
        rows = tapes[arm] = []
        for i, text in enumerate(inputs[file].decode().splitlines()[1:]):
            delay, *packet = text.split()
            q, tick, idx, _, _, flags, pause, action = map(int, packet)
            assert not pause and 10 <= tick <= 1737
            if arm == "S":
                parts[(tick - 10) // 27].append(i)
            # The additional G installation runs during a sample.
            from_callback = bool(guarded and arm == "R" and tick in guarded.CALLBACK_INSTALLS)
            if from_callback:
                assert action == 2 and flags & 1
            if arm == "R" and action == 2 and not from_callback:
                assert idx not in targets
                targets[idx] = tick
            rows.append(
                (float(delay), q, idx, 2 if from_callback else int(bool(flags & 1) and action == 1))
            )
    assert len(targets) == 25 and len(tapes["S"]) == 1215
    assert [r[:3] for r in tapes["S"]] == [r[:3] for r in tapes["R"]]
    return meta, tapes, ref, parts, targets


def windows(folder, reference=None, guarded=None):
    meta, tapes, ref, parts, targets = read(folder, reference, guarded)
    inputs = script("continuous")
    endpoints = [sum(t * 120 <= (9 + 27 * i) * 1000000 for t, *_ in inputs) for i in range(65)]
    assert (endpoints[0], endpoints[-1]) == (0, 1129)

    def charges(item, calls, origin):
        key, seq = item["client"], item["seq"]
        piece = seq % 64
        lo, hi = endpoints[piece : piece + 2]
        assert (lo, hi) == (item["from"], item["through"])
        assert bool(hi - lo) <= bool(calls)
        zero = origin - (9 + 27 * piece) / 120
        use_cache = key.upper() == "R"
        prev = item["begin"]
        seen = lo
        contacts = curves = callbacks = before = lead = 0
        for f in calls:
            while seen < f["accepted"]:
                raw = next(log)
                assert raw["client"] == key and int(raw["seq"]) == seq
                t, _, _, flags = inputs[seen]
                seen += 1
                assert (int(raw["id"]), int(raw["due_us"])) == (seen, t)
                a, b = float(raw["arrive"]), float(raw["returned"])
                assert prev <= a <= b <= f["arrive"]
                prev = b
                target = targets.get(seen, 0) if use_cache else 0
                assert int(raw["planned_tick"]) == target
                assert int(raw["action"]) == (2 if target else int(not flags & 1))
                contacts += not flags & 1
                if target:
                    curves += 1
                    gap = zero + target / 120 - b
                    before += gap > 0
                    lead += gap >= 0.001
            assert prev <= f["arrive"] and seen == f["accepted"]
            callbacks += int(bool(f["action"]))
            prev = f["returned"]
        assert seen == hi
        changes = contacts + curves + callbacks if use_cache else len(calls)
        return (
            changes,
            curves + sum(f["action"] == 2 for f in calls),
            dict(
                events=hi - lo,
                contacts=contacts,
                callbacks=callbacks,
                flushed_before=before,
                flushed_1ms=lead,
            ),
        )

    with gzip.open(folder / "events.csv.gz", "rt") as f:
        log = csv.DictReader(f)
        rows = list(
            stats.read_windows(
                folder, meta, 27 / 120, tapes, ref, parts, delivery=charges, offset=1 / 120
            )
        )
        assert next(log, None) is None
    return meta, rows


def verify(folder, write=False, reference=None, guarded=None):
    if not __debug__:
        raise RuntimeError("Use assertions")
    meta, rows = windows(folder, reference, guarded)
    grouped = list(stats.group(rows, "R"))
    totals = list(
        stats.aggregate(rows, "R", 1218 if guarded else 1222, ADDITIONAL, 26 if guarded else 25)
    )
    for r in totals:
        assert (r["events"], r["contacts"], r["callbacks"]) == (
            2258,
            1592,
            (794 if guarded else 802) if r["arm"] == "R" else 1318,
        )
    print(
        meta["machine"],
        len(rows),
        "intervals",
        sum(r["events"] for r in rows),
        "receipts",
        sum(r["frames"] for r in rows),
        "images",
    )
    if meta["probe"]:
        if write:
            raise RuntimeError("Probe excluded from timing")
        return
    result = stats.results(grouped, totals, "R")
    tables = {
        "windows.csv": rows,
        "quartets.csv": grouped,
        "totals.csv": totals,
        "split.csv": list(stats.split(rows, "R")),
        "summary.csv": [result],
    }
    with TemporaryDirectory() as d:
        for k, values in tables.items():
            p = Path(d) / k
            stats.write_table(p, values)
            if write:
                (folder / k).write_bytes(p.read_bytes())
            else:
                assert (folder / k).read_bytes() == p.read_bytes(), k
    print(result)
    return meta["source"]["KIT.sha256"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--write", action="store_true")
    p.add_argument(
        "--reference", type=Path, help="Audited, uninterrupted event study on the same chip and OS"
    )
    args = p.parse_args()
    ids = [
        verify(f.resolve(), args.write, args.reference)
        for f in args.folders or [HERE / "m4", HERE / "m5"]
    ]
    assert len(set(ids)) == 1
