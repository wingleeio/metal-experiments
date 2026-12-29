"""Audit the admission decisions from raw GPU completions. Never remove a skipped request."""

from __future__ import annotations
import argparse, csv, gzip, io, json, math, statistics as st, sys, subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter, deque

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.admission import source, run, schedule
from surface.arrival.phase import compare, cover
from surface.arrival.images import sha, digest, checked_sources
from surface.center.report import meter, power
from surface.bands.run import displacement
from surface.arrival.admission.source import HERE, ROOT

EPS = 3e-9
PERIOD = 1.0 / 120
Q16 = 65536.0
ARMS = "RGNA"


def pct(data, percent=99):
    return sorted(data)[math.ceil(percent * len(data) / 100.0) - 1] if data else 0.0


def reserve(history, eps=0.0):
    if len(history) < 16:
        return 1000
    return max(2, min(80, math.ceil((pct(history) + eps) * 20000))) * 50


def read(file):
    meta, raw = gzip.decompress(file.read_bytes()).split(b"\n", 1)
    body, evt = raw.split(b"EVENTS\n")
    parsed = lambda t: list(csv.DictReader(io.StringIO(t.decode())))
    rows = [{k: float(v) for k, v in x.items()} for x in parsed(body)]
    events = [{k: float(v) for k, v in x.items()} for x in parsed(evt)]
    return json.loads(meta), rows, events


def costs(
    folder,
    meta,
    spec,
    ops,
    samples,
    energy,
    previous,
    *,
    policy=None,
    readonly_rows=False,
    previews=False,
    cpu_patch=False,
    require_return=False,
):
    # A ready immutable texture can bypass render slots. Never charge it a
    # fictional GPU interval or offer it before the host has handed it off.
    assert not cpu_patch or (require_return and policy == "N" and not readonly_rows and not previews)
    assert not previews or readonly_rows
    assert not readonly_rows or (require_return and policy == "N")
    scenario, block, phase, arm = spec
    name = f"{scenario}-{block}-{arm}"
    path = folder / (name + ".log.gz")
    assert sha(path) == meta["log"][name]
    m, rows, receipts = read(path)
    assert (m["arm"], m["phase"]) == (arm, phase) and m["attempts"] == len(rows)
    assert m["thermal"] in (0, 1) and m["peak"] >= m["footprint"] > 0
    assert m["requests"] == 1215 and len(receipts) == 1129
    assert previous < m["start"] <= rows[0]["entry"] <= rows[-1]["decision"] <= m["drain"] <= m["end"]
    assert m["end"] >= m["zero"] + 1742 * PERIOD - EPS
    for key in ("mutations", "early", "installs", "callbacks"):
        assert m[key] == samples[-1]["R"][key], (key, name, m[key], samples[-1]["R"][key])
    assert m["cpu_ms"] > 0 and m["process_nj"] > 0 and m["instructions"] > 0
    positions = iter(samples)
    it = iter(rows)
    busy = [None, None]
    history = deque(maxlen=128)
    if policy is None:
        policy = arm
    assert policy in ARMS
    skip = policy in "NA"
    wanted = []
    ended = []
    lease = 0.0
    cursor = 0
    total = dirty = delivered = receipt_changes = early = calls = 0
    prior = m["start"]
    for code, stamp, number, identifier, q, flags, ns, hold in ops:
        if code:
            e = receipts[delivered]
            delivered += 1
            assert e["id"] == number == delivered
            assert (
                prior <= e["begin"] <= e["end"] and e["begin"] >= m["zero"] + stamp / 120000000.0 - EPS
            )
            prior = e["end"]
            assert e["action"] in (0, 1, 2) and (flags & 1 or e["action"] == 1)
            if e["action"] == 2:
                assert flags & 1 and e["target"] > 0
            else:
                assert not e["target"]
            receipt_changes += e["action"] != 0
            early += e["action"] == 2
            continue
        model = next(positions)
        assert model["tick"] == stamp
        v = model["R"]
        if not number and not dirty:
            assert not v["call"]
            continue
        r = next(it)
        assert all(math.isfinite(n) for n in r.values())
        assert r["i"] == total and r["tick"] == stamp and r["request"] == number
        assert r["accepted"] == identifier == v["accepted"] and r["q16"] == q == v["q"]
        assert r["active"] == v["pending"] and r["owner"] == v["call"]
        assert r["install"] == v["installs"] and r["early"] == v["early"] == early
        assert r["accepted"] == delivered
        calls += int(r["owner"])
        due = m["zero"] + stamp * PERIOD
        assert abs(r["due"] - due) < EPS
        if number:
            assert number == len(wanted) + 1
            dirty = number
            wanted.append(r)
        if hold:
            lease = due + hold * 1.0e-9
        assert abs(lease - r["lease"]) < EPS
        assert r["entry"] >= due + ns * 1.0e-9 - EPS and prior <= r["entry"] <= r["decision"]
        total += 1
        prior = r["decision"]
        # The batch verifier separately proves the source, time and
        # completion of each speculative texture. An ordinary arm cannot
        # gain fractional credit through the extra lane field.
        view = (readonly_rows and not (q & 65535)) or (previews and r["lane"])
        if skip:
            assert not r["waited"]
            for k in range(2):
                if int(r["retired"]) & (1 << k):
                    old = busy[k]
                    assert old and old["end"] <= prior + EPS
                    history.append(old["end"] - old["entry"])
                    busy[k] = None
            mask = sum(1 << k for k in range(2) if busy[k] is None)
            assert r["free"] == (0 if prior < lease else mask) or abs(prior - lease) < EPS
            if policy == "N":
                assert not r["reserve"]
            else:
                assert r["reserve"] % 50 == 0 and reserve(history, -EPS) <= r["reserve"] <= reserve(
                    history, EPS
                )
            limit = due + PERIOD
            room = limit - prior
            guard = r["reserve"] * 1.0e-6
            code = 1 if room <= 0 else 2 if not (view or r["free"]) else 3 if room <= guard else 0
            assert r["code"] == code or abs(room) < EPS or abs(room - guard) < EPS
        else:
            assert not r["code"] and not r["free"] and not r["reserve"] and not r["retired"]
            assert r["slot"] == cursor and r["waited"] in (0, 1, 2, 3)
            assert prior >= lease - EPS
            if busy[cursor]:
                assert busy[cursor]["end"] <= prior + EPS
                busy[cursor] = None
        if r["code"]:
            assert (
                skip
                and r["slot"] == 2
                and not any(r[k] for k in ("submit", "returned", "inflight", "start", "end"))
            )
            continue
        slot = int(r["slot"])
        assert prior <= r["submit"] <= r["returned"] <= m["drain"]
        if view:
            assert r["slot"] == 2 and r["start"] == r["end"] == 0
        else:
            if busy[cursor]:
                cursor ^= 1
            assert slot == r["slot"] == cursor and busy[slot] is None
            cursor ^= 1
            if cpu_patch:
                # CPU mutation also requires a write slot. Its lease ends
                # synchronously at handoff in this producer-only workload.
                assert not r["start"] and not r["end"] and r["backing"] > 0
            else:
                assert r["submit"] <= r["start"] < r["end"] <= m["drain"]
                busy[slot] = r
        prior = r["returned"]
        r["ready"] = max(prior, r["end"]) if require_return else r["end"]
        assert r["inflight"] == sum(bool(x) for x in busy)
        ended.append(r)
        dirty = 0
    assert m["incomplete"] == dirty and next(it, None) is None and next(positions, None) is None
    assert len(wanted) == 1215 and ended and not dirty
    assert m["mutations"] == receipt_changes + calls and early == m["early"]
    assert m["final"] == meta["last"] and ended[-1]["q16"] == wanted[-1]["q16"]
    # Credits use completed images only. A visible position can match a
    # repeated request even if no new command was submitted for that date.
    commands = [r for r in ended if r["end"]]
    assert all(a["end"] <= b["end"] for a, b in zip(commands, commands[1:]))
    # A newer CPU result can be ready before an older command. Use the
    # newest completed request at each deadline, never roll back on retirement.
    arrivals = sorted(range(len(ended)), key=lambda i: ended[i]["ready"])
    pos = 0
    at = -1
    streak = longest = stale = 0
    errors = []
    for r in wanted:
        while pos < len(arrivals) and ended[arrivals[pos]]["ready"] <= r["due"] + PERIOD:
            at = max(at, arrivals[pos])
            pos += 1
        if at >= 0:
            errors.append(abs(displacement(r["q16"] / Q16, ended[at]["q16"] / Q16)))
        if at < 0 or ended[at]["q16"] != r["q16"]:
            streak += 1
            stale += 1
            longest = max(longest, streak)
        else:
            streak = 0
    declined = Counter(int(r["code"]) for r in wanted)
    late = sum(r["code"] == 0 and r["ready"] > r["due"] + PERIOD for r in wanted)
    issued = sum(r["code"] == 0 for r in wanted)
    misses = late + 1215 - issued
    total_time = m["end"] - m["start"]
    counters = power(energy, m["start"], m["end"])
    assert counters["energy_coverage"] >= 0.8
    last_end = 0.0
    gpu = 0.0
    for item in sorted(commands, key=lambda y: y["start"]):
        gpu += max(0.0, item["end"] - max(last_end, item["start"]))
        last_end = max(last_end, item["end"])
    return dict(
        scenario=scenario,
        block=block,
        phase=phase,
        arm=arm,
        submitted=len(ended),
        expired=declined[1],
        busy=declined[2],
        budget=declined[3],
        skipped=1215 - issued,
        late=late,
        missed=misses,
        retries=len(rows) - 1215,
        retry_submitted=len(ended) - issued,
        expired_submissions=sum(r["submit"] >= r["due"] + PERIOD for r in ended),
        late_retries=sum(not r["request"] and r["ready"] > r["due"] + PERIOD for r in ended),
        waits=sum(bool(r["waited"]) for r in rows),
        gpu_waits=sum(bool(int(r["waited"]) & 2) for r in rows),
        behind=stale,
        longest=longest,
        peak_error_px=max(errors, default=0.0),
        gate_p99_us=pct([1.0e6 * (r["decision"] - r["entry"]) for r in rows]),
        gate_max_ms=max(1000 * (r["decision"] - r["entry"]) for r in rows),
        through_submit_p99_us=pct([1.0e6 * (r["returned"] - r["entry"]) for r in ended]),
        gpu_p99_us=pct([1.0e6 * (r["end"] - r["start"]) for r in commands]),
        overdue_max_ms=max(1.0e3 * (r["ready"] - r["due"]) for r in ended),
        receipt_p99_us=pct([1.0e6 * (e["end"] - e["begin"]) for e in receipts]),
        contact_p99_us=pct(
            [
                1.0e6 * (e["end"] - m["zero"] - r[1] / 120000000.0)
                for e, r in zip(receipts, [x for x in ops if x[0]])
                if not r[5] & 1
            ]
        ),
        on_time_installs=sum(
            e["action"] == 2 and e["end"] < m["zero"] + e["target"] * PERIOD for e in receipts
        ),
        cpu_ms=m["cpu_ms"],
        gpu_ms=gpu * 1000,
        instructions=m["instructions"],
        process_mj=m["process_nj"] / 1000000,
        end_mib=m["footprint"] / 1048576.0,
        peak_mib=m["peak"] / 1048576.0,
        seconds=total_time,
        thermal=m["thermal"],
        coverage=counters["energy_coverage"],
        gpu_mw=counters["gpu_mw"],
        gpu_mj=counters["gpu_mw"] * total_time,
        mutations=m["mutations"],
        callbacks=m["callbacks"],
        installs=m["installs"],
        early=m["early"],
    ), m["end"]


SUMS = """submitted expired busy budget skipped late missed retries retry_submitted expired_submissions late_retries waits gpu_waits behind on_time_installs""".split()


def totals(rows, arms=ARMS):
    for scenario in ("normal", "stress"):
        for k in arms:
            cases = [r for r in rows if r["scenario"] == scenario and r["arm"] == k]
            if not cases:
                continue
            result = dict(scenario=scenario, arm=k, runs=len(cases), requests=1215 * len(cases))
            for name in cases[0]:
                if name in ("scenario", "block", "phase", "arm"):
                    continue
                v = [t[name] for t in cases]
                result[name] = (
                    sum(v)
                    if name in SUMS
                    else max(v)
                    if name in ("overdue_max_ms", "longest", "gate_max_ms", "peak_error_px")
                    else st.median(v)
                )
            result.update(pooled_mw=sum(r["gpu_mj"] for r in cases) / sum(r["seconds"] for r in cases))
            yield result


def differences(rows, comparisons=("RG", "GN", "GA", "NA"), extra=()):
    for scenario in ("normal", "stress"):
        for k, v in comparisons:
            x, y = ([r for r in rows if r["scenario"] == scenario and r["arm"] == a] for a in (k, v))
            if not x:
                continue
            assert [r["block"] for r in x] == [r["block"] for r in y]
            for metric in (
                "missed",
                "behind",
                "submitted",
                "expired_submissions",
                "late",
                "gate_max_ms",
                "contact_p99_us",
                "through_submit_p99_us",
                "gpu_p99_us",
                "cpu_ms",
                "gpu_ms",
                "instructions",
                "process_mj",
                "end_mib",
                "peak_mib",
                "gpu_mw",
                *extra,
            ):
                pairs = [(i[metric], j[metric]) for i, j in zip(x, y)]
                yield dict(
                    scenario=scenario,
                    reference=k,
                    arm=v,
                    metric=metric,
                    lower=sum(a > b for a, b in pairs),
                    n=len(pairs),
                    delta=st.median(y - x for x, y in pairs),
                    percent=st.median((b / a - 1) * 100 for a, b in pairs)
                    if all(a > 0 for a, b in pairs)
                    else "",
                    **{"change_" + str(i): b - a for i, (a, b) in enumerate(pairs, 1)},
                )


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Use assertions")
    m = json.loads((folder / "environment.json").read_bytes())
    checked_sources(m["source"], run.FILES)
    assert m["status"] == 0 and m["meter"] == sha(folder / "energy.csv")
    steps = [list(r) for r in schedule.ordering()]
    if m["probe"]:
        steps = [r for r in steps if r[1] == 1 and r[0] == "stress"]
    assert m["schedule"] == steps and len(m["log"]) == len(steps)
    meter_data = meter(folder)
    original = json.loads((run.REF.parent / "environment.json").read_bytes())
    assert sha(run.REF) == original["images"]["R"]["sha256"]
    m["last"] = original["images"]["R"]["last"]
    tapes = {}
    with TemporaryDirectory() as d:
        here = Path(d)
        native = here / "test"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O3",
                HERE / "test.c",
                "-lm",
                "-o",
                native,
            ],
            check=True,
        )
        subprocess.run([native], check=True)
        for k in "RG":
            folder_bin = here / k
            bin = cover.compile_owner(folder_bin, k)
            for n in ("Arrival.h", "Events.h", "Glide.h", "Relay.h"):
                assert sha(folder_bin / n) == m["source"][f"build/admit/{k}/{n}"]
            assert m["images"][k] == run.validate((folder / (k + ".csv")).read_bytes(), k)
            points, payload = tapes[k] = schedule.tape(bin)
            assert m["scripts"][k] == {k: digest(schedule.encode(v)) for k, v in payload.items()}
    assert tapes["R"][1] == tapes["G"][1]
    rows = []
    previous = 0.0
    for spec in steps:
        path = "R" if spec[-1] == "R" else "G"
        samples, plans = tapes[path]
        item, previous = costs(folder, m, spec, plans[spec[0]], samples, meter_data, previous)
        rows.append(item)
    sums = list(totals(rows))
    for tag, g in (("trials", rows), ("summary", sums), ("differences", list(differences(rows)))):
        compare.table(folder / (tag + ".csv"), g, write)
    print(
        m["machine"],
        len(rows),
        "trials",
        "including",
        sum(r["retries"] for r in rows),
        "additional attempts",
    )
    for r in sums:
        print(
            r["scenario"],
            r["arm"],
            *(
                r[k]
                for k in (
                    "missed",
                    "behind",
                    "skipped",
                    "late",
                    "waits",
                    "gpu_waits",
                    "expired_submissions",
                )
            ),
        )
    return sums


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    verify(args.folder.resolve(), args.write)
