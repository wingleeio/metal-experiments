"""Reconstruct the balanced local GPU readings from frames and meter intervals."""

from __future__ import annotations
import argparse, csv, gzip, json, math, sys
from itertools import combinations
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.balance import run
from surface.center.report import checked_sources, write_table, union


def read_inputs(folder, meta):
    ref = json.loads((run.REF / "environment.json").read_text())
    checked_sources(meta["source"], run.FILES)
    assert set(meta["sha256"]) == {
        "energy.csv",
        "frames.csv.gz",
        "slices.json.gz",
        "audit-S.csv.gz",
        "audit-J.csv.gz",
    }
    for k, h in meta["sha256"].items():
        assert run.sha(folder / k) == h
    for name in ("bench.m", "scroll.metallib"):
        assert meta["source"]["build/balance/" + name] == ref["source"]["build/paired/" + name]
    assert meta["quiet"] == run.QUIET and meta["gap"] == run.GAP
    assert set(meta["clients"]) == set(run.CLIENTS)
    tapes = {}
    for arm in "SJ":
        file = folder / f"input-{arm}.txt"
        assert run.sha(file) == ref["positions"][arm]
        count, *raw = file.read_text().splitlines()
        n, duration = count.split()
        assert int(n) == len(raw) == 1215 and 14.0 < float(duration) < 15.0
        assert gzip.decompress((folder / f"audit-{arm}.csv.gz").read_bytes()) == run.expected(arm, ref)
        for name in (arm, arm.lower()):
            x = meta["clients"][name]
            assert (x["arm"], x["count"], x["regions"]) == (arm, int(n), 0) and x["rate"] > 0
            assert x["bytes"] == json.loads((run.REF / f"{arm}-1.json").read_text())["storage"]
        tapes[arm] = [
            (float(t), int(q), int(ident), int(action))
            for t, q, tick, ident, evt, offset, f, b, action in (line.split() for line in raw)
        ]
    assert [x[:3] for x in tapes["S"]] == [x[:3] for x in tapes["J"]]
    return float(duration) / run.PIECES, tapes, ref


def reconstruct(folder):
    meta = json.loads((folder / "environment.json").read_text())
    length, tapes, ref = read_inputs(folder, meta)
    rounds = 1 if meta["probe"] else run.ROUNDS
    assert meta["order"] == run.order()[: rounds * run.PIECES]
    replays = [[] for _ in range(run.PIECES)]
    for i, (t, _, _, _) in enumerate(tapes["S"]):
        j = next(j for j in range(run.PIECES) if length * j <= t < length * (j + 1))
        replays[j].append(i)
    yield from read_windows(folder, meta, length, tapes, ref, replays)


def read_windows(folder, meta, length, tapes, ref, replays, *, delivery=None, offset=0.0):
    rounds = 1 if meta["probe"] else run.ROUNDS
    with (folder / "energy.csv").open() as f:
        data = list(csv.DictReader(f))
    with gzip.open(folder / "slices.json.gz", "rt") as f:
        windows = json.load(f)
    assert len(data) == 2 * len(windows) == rounds * run.PIECES * 8
    last = 0.0
    seen = dict.fromkeys(meta["clients"], 0)
    with gzip.open(folder / "frames.csv.gz", "rt") as f:
        frames = csv.DictReader(f)
        for idx, item in enumerate(windows):
            seq = idx // 4
            name = meta["order"][seq][idx % 4]
            arm = name.upper()
            piece = seq % run.PIECES
            assert (name, seq) == (item["client"], item["seq"])
            assert 0 <= item["thermal"] < 2
            for j in (2 * idx, 2 * idx + 1):
                meter = {k: float(v) for k, v in data[j].items()}
                assert 0 < meter["start"] < meter["end"] and (
                    not last or abs(last - meter["start"]) < 1.0e-7
                )
                assert math.isfinite(meter["gpu_mj"]) and meter["gpu_mj"] >= 0
                last = meter["end"]
                elapsed = last - meter["start"]
                if j % 2 == 0:
                    assert elapsed >= run.GAP - 0.001
            origin = item["origin"] / meta["clients"][name]["rate"]
            assert meter["start"] <= item["begin"] <= origin + 1.0e-6
            assert origin <= item["drained"] + 1.0e-6 <= item["end"] + 1.0e-6 <= last
            assert item["end"] - origin >= length - 1.0e-5 and last - item["end"] >= run.QUIET - 0.001
            assert 0 <= item["cpu"] < elapsed and item["energy"] >= 0 and item["instructions"] >= 0
            points = replays[piece]
            assert seen[name] == item["lo"] and points == list(range(item["lo"], item["hi"]))
            seen[name] = item["hi"]
            if piece + 1 == run.PIECES:
                assert item["last"] == ref["images"][arm]["last"] and seen[name] == 1215
                seen[name] = 0
            else:
                assert "last" not in item
            prev = item["begin"]
            intervals = []
            slots = []
            calls = []
            late = []
            waits = actions = curves = arrivals = 0
            for i in points:
                raw = next(frames)
                assert raw.pop("client") == name and int(raw.pop("seq")) == seq
                c = {k: float(v) for k, v in raw.items()}
                assert all(math.isfinite(v) for v in c.values())
                assert (c["due"], c["q16"], c["accepted"], c["action"]) == tapes[arm][i] and c["i"] == i
                keys = ("arrive", "begin", "encoded", "producer", "layer", "composition", "returned")
                clocks = [prev, *[c[k] for k in keys], item["drained"]]
                assert clocks == sorted(clocks)
                prev = c["returned"]
                assert c["layer"] <= c["ca_start"] < c["ca_end"] <= item["drained"]
                intervals.append((c["ca_start"], c["ca_end"]))
                if arm == "S":
                    assert c["encoded"] <= c["app_start"] < c["app_end"] <= item["drained"]
                    intervals.append((c["app_start"], c["app_end"]))
                else:
                    assert c["app_start"] == c["app_end"] == 0 and c["begin"] == c["producer"]
                assert c["waited"] in ((0, 1, 2, 3) if arm == "S" else (0, 1))
                if len(slots) < 2:
                    assert not c["waited"]
                else:
                    assert slots[-2] <= c["begin"]
                slots.append(max(c["app_end"], c["ca_end"]))
                if delivery is not None:
                    calls.append(c)
                due = origin + c["due"] - length * piece + offset
                late.append(c["ca_end"] - due)
                arrivals += c["arrive"] - due > 1.0 / 120
                waits += bool(c["waited"])
                actions += bool(c["action"])
                curves += c["action"] == 2
            extra = {}
            if delivery is not None:
                actions, curves, extra = delivery(item, calls, origin)
            yield dict(
                round=seq // run.PIECES + 1,
                piece=piece,
                seq=seq,
                order=idx % 4,
                client=name,
                arm=arm,
                frames=len(points),
                actions=actions,
                animations=curves,
                commands=len(intervals),
                waits=waits,
                gpu_mj=meter["gpu_mj"],
                seconds=elapsed,
                gpu_mw=meter["gpu_mj"] / elapsed,
                cpu_ms=item["cpu"] * 1e3,
                gpu_ms=union(intervals) * 1e3,
                process_mj=item["energy"] / 1e6,
                instructions=item["instructions"],
                thermal=item["thermal"],
                late=sum(t > 1.0 / 120 for t in late),
                late_arrival=arrivals,
                longest_ms=1e3 * max(late, default=0.0),
                **extra,
            )
        assert next(frames, None) is None and not any(seen.values())


def group(rows, other="J"):
    for start in range(0, len(rows), 4):
        q = rows[start : start + 4]
        assert len(set(r["seq"] for r in q)) == 1
        assert len(set(r["frames"] for r in q)) == 1
        arms = "".join(r["arm"] for r in q)
        assert arms in ("S" + other * 2 + "S", other + "SS" + other)

        def vals(key):
            return {r["client"]: r[key] for r in q}

        def difference(key):
            x = vals(key)
            return ((x[other] + x[other.lower()]) - (x["S"] + x["s"])) * 0.5

        watts = vals("gpu_mw")
        seconds = vals("seconds")
        yield dict(
            round=q[0]["round"],
            piece=q[0]["piece"],
            frames=q[0]["frames"],
            first=arms[0],
            delta_mw=difference("gpu_mw"),
            delta_mj=difference("gpu_mj"),
            redraw_control_mw=watts["s"] - watts["S"],
            cache_control_mw=watts[other.lower()] - watts[other],
            span_ms=1000 * (max(seconds.values()) - min(seconds.values())),
            delta_cpu_ms=difference("cpu_ms"),
            delta_gpu_ms=difference("gpu_ms"),
        )


def aggregate(data, other="J", cached_changes=982, additional=(), animations=25):
    sums = (
        "frames",
        "actions",
        "animations",
        "commands",
        "waits",
        "late",
        "late_arrival",
        "seconds",
        "gpu_mj",
        "gpu_ms",
        "cpu_ms",
        "process_mj",
        "instructions",
    )
    for i in sorted({x["round"] for x in data}):
        for arm in ("S", other):
            rows = [v for v in data if v["arm"] == arm and v["round"] == i]
            assert len(rows) == 2 * run.PIECES
            total = {key: sum(x[key] for x in rows) for key in (*sums, *additional)}
            assert (total["frames"], total["actions"], total["animations"]) == (
                2430,
                2430 if arm == "S" else 2 * cached_changes,
                0 if arm == "S" else 2 * animations,
            )
            assert total["commands"] == total["frames"] * (2 if arm == "S" else 1)
            yield dict(
                round=i,
                arm=arm,
                **total,
                gpu_mw=total["gpu_mj"] / total["seconds"],
                longest_ms=max(x["longest_ms"] for x in rows),
            )


def permutation(active):
    """Conditional on the observed four readings. Reassign which code occupies the outer two times."""
    rng = Random(48707168)
    choices = [sum(1 << x for x in combo) for combo in combinations(range(run.ROUNDS), run.ROUNDS // 2)]
    by_piece = {}
    for pair in active:
        # A 1 bit puts S on the outside. Then J wins if the two
        # inner readings' sum is smaller than the two outer ones.
        d = pair["delta_mw"] * (1 if pair["first"] == "S" else -1)
        by_piece.setdefault(pair["piece"], []).append(d)
    counts = []
    bits = [bin(x).count("1") for x in range(1 << run.ROUNDS)]
    for seq in by_piece.values():
        assert len(seq) == run.ROUNDS
        pos = sum((v > 0) << i for i, v in enumerate(seq))
        neg = sum((v < 0) << i for i, v in enumerate(seq))
        counts.append([bits[neg & mask] + bits[pos & ~mask] for mask in choices])
    observed = sum(r["delta_mw"] < 0 for r in active)
    more = sum(sum(rng.choice(count) for count in counts) >= observed for _ in range(19999))
    return (1 + more) / 20000.0


def results(quartets, totals, other="J"):
    active = [q for q in quartets if q["frames"]]

    def diff(data, key="delta_mw"):
        return median(r[key] for r in data)

    a = diff(active)
    idle = diff([r for r in quartets if not r["frames"]])
    s = diff(active, "redraw_control_mw")
    j = diff(active, "cache_control_mw")
    sf, jf = (diff([q for q in active if q["first"] == k]) for k in ("S", other))
    prob = permutation(active)

    def pool(k):
        group = [r for r in totals if r["arm"] == k]
        return sum(r["gpu_mj"] for r in group) / sum(r["seconds"] for r in group)

    saw = sum(t["gpu_mj"] < r["gpu_mj"] for r, t in zip(totals[::2], totals[1::2]))
    d = pool(other) - pool("S")
    local = a < 0 and max(sf, jf) < 0 and prob < 0.01 and max(abs(v) for v in (s, j, idle)) < abs(a) / 2
    return dict(
        active=len(active),
        inactive=len(quartets) - len(active),
        lower=sum(q["delta_mw"] < 0 for q in active),
        active_mw=a,
        redraw_first=sf,
        handoff_first=jf,
        inactive_mw=idle,
        corrected_mw=a - idle,
        redraw_control=s,
        handoff_control=j,
        permutation_p=prob,
        local=int(local),
        lower_rounds=saw,
        pooled_mw=d,
        overall=int(local and saw >= 13 and d < 0),
    )


def split(data, other="J"):
    """Descriptive follow-up to the registered tests. Keep all intervals."""
    for arm in ("S", other):
        rows = [r for r in data if r["arm"] == arm]
        total = 0.0
        for active in (True, False):
            group = [r for r in rows if bool(r["frames"]) == active]
            joules = sum(r["gpu_mj"] for r in group) / 1000
            seconds = sum(r["seconds"] for r in group)
            total += joules
            yield dict(
                arm=arm,
                active=int(active),
                windows=len(group),
                commands=sum(r["commands"] for r in group),
                seconds=seconds,
                gpu_j=joules,
                gpu_mw=joules * 1000 / seconds,
            )
        assert abs(total - sum(r["gpu_mj"] for r in rows) / 1000) < 1.0e-5


def verify(folder, write=False):
    if not __debug__:
        raise ValueError("Enable assertions")
    rows = list(reconstruct(folder))
    pairs = list(group(rows))
    totals = list(aggregate(rows))
    probe = len(totals) == 2
    if probe and write:
        raise ValueError("A probe is excluded from timing.")
    print(
        len(rows),
        "windows",
        sum(r["frames"] for r in rows),
        "images",
        sum(r["commands"] for r in rows),
        "commands",
    )
    if probe:
        return
    summary = results(pairs, totals)
    print(summary)
    tabs = {
        "quartets.csv": pairs,
        "windows.csv": rows,
        "totals.csv": totals,
        "summary.csv": [summary],
        "split.csv": list(split(rows)),
    }
    with TemporaryDirectory() as d:
        for filename, items in tabs.items():
            path = Path(d) / filename
            write_table(path, items)
            if write:
                (folder / filename).write_bytes(path.read_bytes())
            else:
                assert (folder / filename).read_bytes() == path.read_bytes(), filename


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=run.HERE / "data")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    verify(a.folder, a.write)
