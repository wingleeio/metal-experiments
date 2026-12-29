"""Reconstruct bracketed energy and elapsed Metal work from all slices."""

from __future__ import annotations
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.switch import run
from surface.center.report import checked_sources, write_table, union, quantile

COMPARISONS = ("SF", "SB", "BF", "IS", "IB", "IF")


def parse(folder):
    meta = json.loads((folder / "environment.json").read_text())
    checked_sources(meta["source"], run.FILES)
    assert set(meta["sha256"]) == {"energy.csv", "slices.json.gz", "frames.csv.gz"}
    for k, v in meta["sha256"].items():
        assert run.sha(folder / k) == v
    ref = json.loads((run.REF / "environment.json").read_text())
    assert meta["source"]["build/switch/bench.m"] == ref["source"]["build/replica/bench.m"]
    assert (
        meta["source"]["build/switch/scroll.metallib"] == ref["source"]["build/replica/scroll.metallib"]
    )
    assert meta["gap"] == run.GAP and meta["quiet"] == run.QUIET
    tape = folder / "input-S.txt"
    assert run.sha(tape) == meta["tape"] == ref["positions"]["S"]
    top, *lines = tape.read_text().splitlines()
    count, duration = top.split()
    stream = [(float(a), int(b)) for a, b in (line.split() for line in lines)]
    assert len(stream) == int(count) == 1091
    length = float(duration) / run.PIECES
    total = run.PIECES * (1 if meta["probe"] else run.ROUNDS)
    assert meta["order"] == run.order()[:total]
    assert set(meta["clients"]) == set("SBF")
    for k, x in meta["clients"].items():
        assert x["arm"] == k and x["count"] == 1091 and x["rate"] > 0
        prim = json.loads((run.REF / (k + "-1.json")).read_text())
        assert x["bytes"] == prim["storage"] and x["regions"] == prim["bands"]
    with (folder / "energy.csv").open() as f:
        data = list(csv.DictReader(f))
    with gzip.open(folder / "slices.json.gz", "rt") as f:
        chunks = json.load(f)
    assert len(data) == 2 * len(chunks) == total * 8
    with gzip.open(folder / "frames.csv.gz", "rt") as f:
        yield from combine(meta, ref, stream, length, data, chunks, iter(csv.DictReader(f)))


def combine(meta, ref, stream, length, data, chunks, frames):
    last = 0
    seen = dict.fromkeys("SBF", 0)
    for index, p in enumerate(chunks):
        arm, seq = p["arm"], p["seq"]
        piece = seq % run.PIECES
        assert seq == index // 4 and meta["order"][seq][index % 4] == arm
        for gap in (True, False):
            e = {k: float(v) for k, v in data[2 * index + int(not gap)].items()}
            assert 0 < e["start"] < e["end"] and (not last or abs(last - e["start"]) < 1.0e-7)
            assert math.isfinite(e["gpu_mj"]) and e["gpu_mj"] >= 0
            last = e["end"]
        elapsed = e["end"] - e["start"]
        assert elapsed >= length + meta["quiet"] - 0.001
        waits = charged = 0
        late = []
        intervals = []
        if arm != "I":
            assert p["lo"] == seen[arm] and 0 <= p["lo"] <= p["hi"] <= len(stream)
            expected = [
                i for i, (t, q) in enumerate(stream) if length * piece <= t < length * (piece + 1)
            ]
            assert expected == list(range(p["lo"], p["hi"]))
            origin = p["origin"] / meta["clients"][arm]["rate"]
            assert 0 <= p["thermal"] < 2
            assert 0 <= p["cpu"] < elapsed
            assert e["start"] <= p["begin"] <= origin + 1.0e-6
            assert origin <= p["drained"] + 1.0e-6 <= p["end"] + 1.0e-6 <= e["end"]
            assert p["end"] - origin >= length - 1.0e-5
            assert e["end"] - p["end"] >= meta["quiet"] - 0.001
            prior = p["begin"]
            slots = []
            for i in expected:
                raw = next(frames)
                assert raw.pop("arm") == arm and int(raw.pop("seq")) == seq
                c = {k: float(v) for k, v in raw.items()}
                assert all(math.isfinite(v) for v in c.values())
                assert c["i"] == i and (c["due"], c["q16"]) == stream[i]
                clocks = [
                    prior,
                    *[
                        c[s]
                        for s in (
                            "arrive",
                            "begin",
                            "encoded",
                            "producer",
                            "layer",
                            "composition",
                            "returned",
                        )
                    ],
                    p["drained"],
                ]
                assert clocks == sorted(clocks)
                prior = c["returned"]
                assert c["layer"] <= c["ca_start"] < c["ca_end"] <= p["drained"]
                intervals.append((c["ca_start"], c["ca_end"]))
                if arm == "S":
                    assert c["encoded"] <= c["app_start"] < c["app_end"] <= p["drained"]
                    intervals.append((c["app_start"], c["app_end"]))
                else:
                    assert c["app_start"] == c["app_end"] == 0
                    assert c["begin"] == c["producer"]
                assert c["waited"] in ((0, 1, 2, 3) if arm == "S" else (0, 1))
                if len(slots) < 2:
                    assert c["waited"] == 0
                else:
                    assert slots[-2] <= c["begin"]
                slots.append(max(c["app_end"], c["ca_end"]))
                waits += bool(c["waited"])
                charged += 1
                late.append(c["ca_end"] - origin - (c["due"] - piece * length))
            if piece == run.PIECES - 1:
                assert p["last"] == ref["images"][arm]["last"] and p["hi"] == len(stream)
                seen[arm] = 0
            else:
                seen[arm] = p["hi"]
                assert "last" not in p
        else:
            assert set(p) == {"arm", "seq"}
        yield dict(
            index=index + 1,
            round=seq // run.PIECES + 1,
            piece=piece,
            arm=arm,
            frames=charged,
            commands=len(intervals),
            seconds=elapsed,
            gpu_mj=e["gpu_mj"],
            gpu_mw=e["gpu_mj"] / elapsed,
            cpu_ms=p.get("cpu", 0) * 1000,
            gpu_ms=1000 * union(intervals),
            process_mj=p.get("energy", 0) / 1.0e6,
            instructions=p.get("instructions", 0),
            waits=waits,
            late=sum(t > 1.0 / 120 for t in late),
            longest_ms=1000 * max(late, default=0),
            thermal=p.get("thermal"),
        )
    assert next(frames, None) is None and not any(seen.values())


def aggregate(rows):
    out = []
    for i in sorted(set(r["round"] for r in rows)):
        for k in run.ARMS:
            part = [r for r in rows if r["round"] == i and r["arm"] == k]
            assert len(part) == run.PIECES
            totals = {
                key: sum(r[key] for r in part)
                for key in (
                    "frames",
                    "commands",
                    "seconds",
                    "gpu_mj",
                    "gpu_ms",
                    "cpu_ms",
                    "process_mj",
                    "instructions",
                    "waits",
                    "late",
                )
            }
            assert totals["frames"] == (0 if k == "I" else 1091)
            assert totals["commands"] == totals["frames"] * (2 if k == "S" else 1)
            out.append(
                dict(
                    round=i,
                    arm=k,
                    **totals,
                    gpu_mw=totals["gpu_mj"] / totals["seconds"],
                    longest_ms=max(r["longest_ms"] for r in part),
                )
            )
    return out


def difference(rows, totals, ref, target):
    def by_arm(data, k):
        return [r for r in data if r["arm"] == k]

    a, b = (by_arm(rows, k) for k in (ref, target))
    assert len(a) == len(b) == run.PIECES * run.ROUNDS
    assert all((x["round"], x["piece"]) == (y["round"], y["piece"]) for x, y in zip(a, b))
    d = [y["gpu_mw"] - x["gpu_mw"] for x, y in zip(a, b)]
    forward, reverse = (
        [v for x, y, v in zip(a, b, d) if (x["index"] < y["index"]) == earlier]
        for earlier in (True, False)
    )
    assert len(forward) == len(reverse) == len(d) // 2
    x, y = (by_arm(totals, k) for k in (ref, target))
    energy = [t["gpu_mj"] - p["gpu_mj"] for p, t in zip(x, y)]
    watts = [t["gpu_mw"] - p["gpu_mw"] for p, t in zip(x, y)]
    n = sum(v < 0 for v in energy)
    return dict(
        reference=ref,
        target=target,
        slices=len(d),
        lower=sum(v < 0 for v in d),
        median_mw=median(d),
        p10_mw=quantile(d, 0.1),
        p90_mw=quantile(d, 0.9),
        reference_first_mw=median(forward),
        target_first_mw=median(reverse),
        replays=len(x),
        lower_energy=n,
        median_replay_mj=median(energy),
        median_replay_mw=median(watts),
        lower_mean_power=sum(t < 0 for t in watts),
        consistent=int(max(median(d), median(forward), median(reverse)) < 0 and n >= 7),
        **{f"delta_mj_{i}": v for i, v in enumerate(energy, 1)},
    )


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    rows = list(parse(folder))
    totals = aggregate(rows)
    probe = len(totals) == 4
    if probe and write:
        raise ValueError("The preliminary probe cannot become a measurement.")
    tables = {"slices.csv": rows, "totals.csv": totals}
    if not probe:
        tables["changes.csv"] = [difference(rows, totals, *pair) for pair in run.COMPARISONS]
    if not probe:
        with TemporaryDirectory() as d:
            for name, table in tables.items():
                p = Path(d) / name
                write_table(p, table)
                if write:
                    (folder / name).write_bytes(p.read_bytes())
                else:
                    assert (folder / name).read_bytes() == p.read_bytes(), name
    print(
        "Probe" if probe else "Measurement",
        len(rows),
        "intervals",
        sum(t["frames"] for t in rows),
        "images",
        sum(t["commands"] for t in rows),
        "commands",
        round(sum(t["seconds"] for t in rows), 2),
        "bracketed seconds",
    )
    for r in tables.get("changes.csv", []):
        print(
            r["reference"] + r["target"],
            "paired mW",
            round(r["median_mw"], 2),
            "lower energy in",
            r["lower_energy"],
            "of 8",
            "consistent",
            bool(r["consistent"]),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=run.HERE / "data")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    verify(a.folder, a.write)
