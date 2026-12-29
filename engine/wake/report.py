"""Verify cost, motion and all local wake deadlines without a GPU."""

from collections import Counter
import json
import math
from statistics import median
from run import HERE, INPUT, KEYS, order, read, reference, sha


def origin(line):
    return (int(line["q16"]) >> 16) + int(line["numerator"]) / int(line["denominator"])


def wrapped(delta):
    return delta - 3072 * round(delta / 3072)


def verify_pixels(rows, gpu):
    assert len(rows) == len(gpu) == 1215
    same = 0
    changed = 0
    error = 0.0
    distance = 0.0
    count = Counter()
    for i, (cpu, hardware) in enumerate(zip(rows, gpu)):
        assert int(cpu["i"]) == i and int(hardware["i"]) == i and cpu["q16"] == hardware["q16"]
        assert int(cpu["max_error"]) == 0 and int(cpu["different"]) == 0
        assert int(cpu["denominator"]) == int(hardware["denominator"]) > 0
        q = int(cpu["q16"])
        assert 0 <= q < 3072 * 65536
        assert len(cpu["sha256"]) == 64 and int(cpu["sha256"], 16) > 0
        if not q % 65536:
            assert hardware["sha256"] == cpu["sha256"]
            same += 1
        changed += cpu["sha256"] != hardware["sha256"]
        error = max(error, abs(origin(cpu) - q / 65536))
        distance = max(distance, abs(origin(cpu) - origin(hardware)))
        assert abs(origin(cpu) - q / 65536) < 0.004 and abs(origin(hardware) - q / 65536) < 0.004
        if not i:
            continue
        for label, left, right in (
            ("cpu", rows[i - 1], cpu),
            ("to_gpu", rows[i - 1], hardware),
            ("to_cpu", gpu[i - 1], cpu),
        ):
            delta = wrapped((q - int(left["q16"])) / 65536.0)
            positions = wrapped(origin(right) - origin(left))
            if delta:
                count[label + "_lost"] += left["sha256"] == right["sha256"]
                count[label + "_reverse"] += delta * positions < 0
                count[label + "_uncertain"] += abs(delta) <= 0.008
                assert abs(delta) <= 0.008 or (
                    delta * positions > 0 and left["sha256"] != right["sha256"]
                )
            else:
                count[label + "_held"] += 1
                count[label + "_churn"] += left["sha256"] != right["sha256"]
    return {
        "integers": same,
        "hash_differences": changed,
        "cpu_error": round(error, 7),
        "cpu_gpu_delta": round(distance, 7),
        **count,
    }


def load(out, ref, archive, *, sources=HERE, sequence=None):
    meta = json.loads((out / "environment.json").read_text())
    assert meta["sources"] == {s: sha(sources / s) for s in INPUT}
    assert set(meta["native"]) == {
        "bench.m",
        "Direct.h",
        "Arrival.h",
        "Glide.h",
        "Relay.h",
        "direct.metallib",
        "resume",
        "bridge-check",
    }
    assert all(len(v) == 64 and int(v, 16) > 0 for v in meta["native"].values())
    assert set(meta["data"]) == {"A.csv", "P.csv", "processes.csv", "samples.csv"}
    assert all(sha(out / k) == v for k, v in meta["data"].items())
    assert type(meta["probe"]) == bool and not (archive and meta["probe"])
    assert type(meta["images_only"]) == bool and not (archive and meta["images_only"])
    assert not (meta["images_only"] and meta["probe"])
    gpu = reference(ref, meta)
    cpu = {k: read(out / (k + ".csv")) for k in "AP"}
    assert cpu["A"] == cpu["P"]
    quality = {k: verify_pixels(cpu[k], gpu[k]) for k in "AP"}
    processes = read(out / "processes.csv")
    samples = read(out / "samples.csv")
    expected = list(order() if sequence is None else sequence)
    width = sum(1 for block, _ in expected if block == 1)
    if meta["images_only"]:
        expected = []
    elif meta["probe"]:
        expected = expected[:width]
    assert len(processes) == len(expected) and len(samples) == 8 * len(expected)
    rows = []
    for j, (block, arm) in enumerate(expected):
        p = processes[j]
        assert int(p["block"]) == block and p["arm"] == arm
        is_bridge = arm[1] in "BMT"
        d = {k: float(v) for k, v in p.items() if k not in ("arm", "sha256")}
        assert all(math.isfinite(n) and n >= 0 for n in d.values())
        assert 0.999 <= d["rest"] and d["cpu"] > 0 and d["elapsed"] >= 8 / 120 - 0.0001
        assert d["peak"] >= max(d[k] for k in ("warm", "idle", "changed", "active")) > 0
        assert d["nj"] > 0 and int(d["thermal"]) in range(4)
        if is_bridge:
            assert (
                d["extra"] > 0 and d["capture"] > 0 and d["prime_end"] > d["prime_start"] >= d["start"]
            )
        else:
            assert d["extra"] == d["capture"] == d["prime_start"] == d["prime_end"] == 0
        v = dict(
            release_cpu_ms=d["retire_cpu"] * 1000,
            block=block,
            arm=arm,
            thermal=int(d["thermal"]),
            capture_ms=1000 * d["capture"],
            setup_ms=d["change"] * 1000,
            setup_cpu_ms=d["change_cpu"] * 1000,
            setup_mj=d["change_nj"] / 1e6,
            cpu_ms=d["cpu"] * 1000,
            energy_mj=d["nj"] / 1e6,
            wall_ms=1000 * d["elapsed"],
            warmup_ms=1000 * (d["prime_end"] - d["prime_start"]),
            elapsed_prime_ms=(d["prime_end"] - d["start"]) * 1000 if is_bridge else 0,
        )
        for k in ("warm", "changed", "idle", "active", "peak", "extra", "retired"):
            v[k + "_mib"] = d[k] / 2**20
        if sequence is not None:
            if arm[1] in "MT":
                assert d["mirror"] > 0 and d["mirror_cpu"] > 0
            else:
                assert d["mirror"] == d["mirror_cpu"] == d["mirror_nj"] == 0
            v.update(
                mirror_ms=1000 * d["mirror"],
                mirror_cpu_ms=1000 * d["mirror_cpu"],
                mirror_mj=d["mirror_nj"] / 1e6,
            )
        ends = []
        durations = []
        limit = 1 / 120
        last = -1
        first_gpu = None
        submitted = 0
        skips = 0
        bridges = 0
        late = 0
        host_end = d["start"]
        last_command = d["prime_end"]
        for i, s in enumerate(samples[8 * j : 8 * j + 8]):
            assert int(s["block"]) == block and s["arm"] == arm and int(s["index"]) == i
            assert s["q16"] == gpu[arm[0]][33 + i]["q16"]
            due, entry, returned, start, finish = [
                float(s[k]) for k in ("due", "entry", "returned", "gpu_start", "gpu_end")
            ]
            assert all(math.isfinite(x) and x >= 0.0 for x in (due, entry, returned, start, finish))
            assert (
                abs(due - (d["start"] + i * limit)) < 5e-8
                and entry >= max(host_end, due - 0.0001)
                and returned >= entry
            )
            host_end = returned
            route = s["route"]
            assert route in ("G", "B", "S")
            if route == "G":
                # GPU command intervals can overlap on one ordered queue.
                # The warm command has already completed before handoff.
                assert start >= max(entry, d["prime_end"]) and finish > start and finish >= last_command
                durations.append(finish - max(start, last_command))
                last_command = finish
                submitted += 1
            else:
                assert start == finish == 0
            if route == "S":
                skips += 1
                ends.append(None)
                continue
            if route == "B":
                assert is_bridge and first_gpu is None
                bridges += 1
            if i == 0 and is_bridge:
                assert route == "B" and d["prime_start"] >= entry
            last = i
            last_route = route
            gap = max(returned, finish) - due
            late += gap > limit
            ends.append(gap * 1000)
            if route == "G" and first_gpu is None:
                first_gpu = i
        assert submitted + skips + bridges == 8 and 0 <= last == int(p["last"])
        assert max(host_end, last_command) <= d["start"] + d["elapsed"] + 5e-8
        assert p["sha256"] == (cpu if last_route == "B" else gpu)[arm[0]][33 + last]["sha256"]
        v.update(
            skips=skips,
            late=late,
            misses=skips + late,
            bridge=bridges,
            draws=submitted,
            gpu_ms=v["warmup_ms"] + 1000 * sum(durations),
            first_gpu=first_gpu,
            first_ms=ends[0],
            first_gpu_ms=ends[first_gpu] if first_gpu is not None else None,
            rest_max_ms=max((x for x in ends[1:] if x is not None), default=None),
            worst_ms=max(x for x in ends if x is not None),
            first_missed=int(ends[0] is None or ends[0] > 1000 / 120),
        )
        rows.append(v)
    return meta, quality, rows


def summary(rows, keys=KEYS):
    groups = {}
    for arm in sorted(keys):
        a = [r for r in rows if r["arm"] == arm]
        hot = sorted([r for r in rows if r["arm"] == arm[0] + "H"], key=lambda x: x["block"])
        assert [r["block"] for r in hot] == [r["block"] for r in a]
        t = {
            k: median(r[k] for r in a)
            for k in (
                "warm_mib",
                "idle_mib",
                "active_mib",
                "retired_mib",
                "release_cpu_ms",
                "peak_mib",
                "extra_mib",
                "setup_ms",
                "setup_cpu_ms",
                "setup_mj",
                "capture_ms",
                "warmup_ms",
                "elapsed_prime_ms",
                "cpu_ms",
                "gpu_ms",
                "energy_mj",
                "wall_ms",
            )
        }
        for k in ("first_ms", "first_gpu_ms", "rest_max_ms", "worst_ms", "elapsed_prime_ms", "bridge"):
            keep = [r[k] for r in a if r[k] is not None]
            t[k + "_max"] = max(keep, default=None)
            t[k + "_med"] = median(keep) if keep else None
        for k in ("misses", "skips", "late", "first_missed", "bridge", "draws"):
            t[k] = sum(r[k] for r in a)
        t["no_draw"] = sum(r["first_gpu"] is None for r in a)
        t["first_gpu_missed"] = sum(
            r["first_gpu_ms"] is not None and r["first_gpu_ms"] > 1000 / 120 for r in a
        )
        t["idle_saving"] = 100 * median(1 - r["idle_mib"] / h["idle_mib"] for r, h in zip(a, hot))
        t["idle_min"] = 100 * min(1 - r["idle_mib"] / h["idle_mib"] for r, h in zip(a, hot))
        t["passes"] = (
            arm[1] in "BMT"
            and len(a) == (12 if keys == KEYS else 16)
            and t["idle_min"] >= 50
            and t["misses"] == t["no_draw"] == 0
        )
        groups[arm] = t
    return groups


def report(out, ref, archive=False):
    meta, quality, rows = load(out, ref, archive)
    print(
        meta["device"], len(rows), "launches, thermal states", dict(Counter(r["thermal"] for r in rows))
    )
    for k, q in quality.items():
        print(k, q)
    if not rows:
        return
    keys = (
        "idle_mib",
        "peak_mib",
        "first_ms_med",
        "first_ms_max",
        "rest_max_ms_max",
        "first_gpu_ms_max",
        "misses",
        "skips",
        "bridge",
        "no_draw",
        "setup_cpu_ms",
        "cpu_ms",
        "gpu_ms",
        "energy_mj",
        "idle_min",
        "passes",
    )
    print("arm", *keys)
    for k, d in summary(rows).items():
        print(k, *[round(d[name], 3) if type(d[name]) == float else d[name] for name in keys])
