"""Reconstruct the real host delay trace and a balanced, fixed set of timed calls."""

from __future__ import annotations
import csv, gzip, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock
from surface.arrival.phase import cover
from surface.arrival.admission.source import ROOT, HERE, BUILD
from surface.arrival.images import sha, digest

METER = HERE.parent / "power/m4"
ACTIVE = {349: 5, 714: 10, 1174: 20, 1539: 50}
FILES = [
    "surface/arrival/power/m4/" + k
    for k in ("input-R.txt", "environment.json", "slices.json.gz", "frames.csv.gz", "overruns.csv")
]


def trace():
    with (METER / "overruns.csv").open() as f:
        worst = max(
            (r for r in csv.DictReader(f) if r["client"].upper() == "R"),
            key=lambda r: float(r["finish_ms"]),
        )
    rounds = int(worst["round"])
    key = worst["client"]
    meta = json.loads((METER / "environment.json").read_bytes())
    assert (key, rounds, int(worst["seq"])) == ("r", 5, 283)
    for k in ("frames.csv.gz", "slices.json.gz"):
        assert sha(METER / k) == meta["sha256"][k]
    sl = json.loads(gzip.decompress((METER / "slices.json.gz").read_bytes()))
    starts = {
        r["seq"]: r["origin"] / meta["clients"][key]["rate"] - (r["seq"] % 64) * 27 / 120 + 1 / 120
        for r in sl
        if r["client"] == key and r["seq"] // 64 + 1 == rounds
    }
    assert len(starts) == 64
    delays = []
    with gzip.open(METER / "frames.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            seq = int(r["seq"])
            if r["client"] != key or seq not in starts:
                continue
            assert int(r["i"]) == len(delays)
            delays.append(max(0, round((float(r["arrive"]) - starts[seq] - float(r["due"])) * 1.0e9)))
    assert len(delays) == 1215 and max(delays) > 70000000
    return delays


def tape(binary):
    wanted = {}
    for n, row in enumerate((METER / "input-R.txt").read_text().splitlines()[1:], 1):
        _, q, t, id, _, _, _, _, _ = row.split()
        wanted[int(t)] = (n, int(q), int(id))
    assert len(wanted) == 1215 and all(i in wanted for i in ACTIVE)
    instructions = clock.timeline("continuous")
    samples = next(clock.evaluate([instructions], binary))
    rows = iter(samples)
    delays = trace()
    normal = []
    stress = []
    for op in instructions:
        if op[0]:
            a = b = (*op, 0, 0)
        else:
            data = next(rows)
            tick = data["tick"]
            v = data["R"]
            record = (0, tick, 0, v["accepted"], v["q"], 0)
            if tick in wanted:
                j, q, idx = wanted[tick]
                assert (q, idx) == (v["q"], v["accepted"])
                record = (0, tick, j, idx, q, 0)
                a = (*record, 0, 0)
                b = (*record, delays[j - 1], ACTIVE.get(tick, 0) * 1000000)
            else:
                assert not v["call"]
                a = b = (*record, 0, 0)
        normal.append(a)
        stress.append(b)
    assert next(rows, None) is None
    return samples, {"normal": normal, "stress": stress}


def encode(records):
    return "".join(" ".join(map(str, r)) + "\n" for r in records).encode("ascii")


def ordering():
    # Every arm occupies each position once under each workload. Adjacent
    # conditions change order by block. R/G compare motion, G/N/A admission.
    labels = ("normal", "stress")
    for group, order in enumerate(("RGAN", "GNRA", "NAGR", "ARNG")):
        for scenario in labels[:: 1 if group % 2 == 0 else -1]:
            phase = 2 * group + labels.index(scenario)
            for arm in order:
                yield scenario, group + 1, phase, arm
