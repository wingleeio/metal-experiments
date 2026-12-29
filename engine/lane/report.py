"""Check receiver order, leases, GPU completion and every packet against the saved tape."""

from __future__ import annotations
import argparse, csv, gzip, io, json, math, sys
from collections import defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from engine.lane.collect import inputs, plan, sha, SOURCES, BUILDS, ARMS
from floor.work import meter, power, states

EPS = 2e-7
PERIOD = 1.0 / 120


def p99(v):
    return sorted(v)[math.ceil(0.99 * len(v)) - 1]


def read(s):
    return list(csv.DictReader(io.StringIO(s)))


def numeric(s):
    return [{k: float(v) if "." in v else int(v) for k, v in row.items()} for row in read(s)]


def output(p, items, write):
    f = io.StringIO()
    w = csv.DictWriter(f, list(items[0]))
    w.writeheader()
    w.writerows(items)
    b = f.getvalue().encode()
    if write:
        p.write_bytes(b)
    assert p.read_bytes() == b, p.name


def prepare(tape):
    dates = []
    packets = {}
    events = []
    offers = []
    for op, t, n, e, q, flags, delay, hold in tape:
        assert not hold
        if op:
            assert n == len(events) + 1
            packets[n] = (t / 120e6, not flags & 1, q)
            events.append(n)
            if not flags & 1:
                offers.append(((t + 999999) // 1000000, n, q))
        elif n:
            assert n == len(dates) + 1
            dates.append((t, e, q, delay))
    assert len(dates) == 1215 and len(events) == 1129 and len(offers) == 796
    direct = {t: (e, q) for t, e, q, _ in dates if packets[e][1]}
    assert len(direct) == 556 and {t: (e, q) for t, e, q in offers} == direct
    return dates, packets, offers


def images(folder, meta, tape, ref, arms=ARMS):
    dates, packets, offers = prepare(tape)
    reference = read((ref / "P.csv").read_text())
    assert len(reference) == 1215
    poses = {(tick, num, q): row for (tick, num, q, _), row in zip(dates, reference)}
    assert len(poses) == 1215
    for k in arms:
        p = folder / (k + ".csv")
        assert sha(p) == meta["images"][k]
        if k != "E":
            assert p.read_bytes() == (ref / "P.csv").read_bytes()
            continue
        items = read(p.read_text())
        sequence = sorted(offers + [(t, e, q) for t, e, q, _ in dates if not packets[e][1]])
        assert len(items) == len(sequence) == 1455 and set(poses) <= set(sequence)
        matched = 0
        for i, (key, r) in enumerate(zip(sequence, items)):
            assert int(r["i"]) == i and key[2] == int(r["q16"])
            assert int(r["max_error"]) <= 1
            if key in poses:
                b = poses[key]
                assert dict(r, i=b["i"]) == b
                matched += 1
            else:
                assert key[2] % 65536 == 0 and int(r["different"]) == 0
        assert matched == 1215


def check_log(
    path, key, phase, tape, samples, late_rows, stalled, *, method=None, painted=True, cpu_write=False
):
    dates, packets, offers = prepare(tape)
    arm = method or key["arm"]
    payload = gzip.decompress(path.read_bytes()).decode()
    first, tail = payload.split("\n", 1)
    m = json.loads(first)
    start = m["zero"]
    assert (m["arm"], m["phase"]) == (key["arm"], phase)
    assert m["start"] < start < m["drain"] <= m["end"] and m["thermal"] < 2
    assert (
        m["peak"] >= m["footprint"] > 0
        and min(m[k] for k in ("cpu_ms", "process_nj", "instructions")) > 0
        and (m["paint_ms"] > 0 if painted else m["paint_ms"] == 0)
    )
    a, c = tail.split("CALLBACKS\n")
    c, d = c.split("EVENTS\n")
    commands, callbacks, events = map(numeric, (a, c, d))
    assert len(events) == 1129 and len(callbacks) == 1215 and m["attempts"] == len(commands)
    if arm == "M":
        assert 1215 <= len(commands) <= 1455
        assert m["cutoffs"] == sum(v["source"] == 1 for v in commands)
    elif arm == "W":
        assert len(commands) == 659 + m["cutoffs"] and 556 <= m["cutoffs"] <= 796
    else:
        assert len(commands) == (1455 if arm == "E" else 1215) and m["cutoffs"] == 0
    last = m["start"]
    for i, e in enumerate(events, 1):
        assert e["id"] == i and last <= e["begin"] <= e["end"]
        assert e["begin"] + EPS >= start + packets[i][0]
        last = e["end"]

    table = {}
    prior = [None] * 3
    slots = [0.0, 0.0]
    writes = []
    discarded = busy = overdue = held = 0
    stamp = m["start"]
    offers = set(offers)
    for i, w in enumerate(commands):
        tick, e, q = w["tick"], w["packet"], w["q"]
        due = start + tick * PERIOD
        ident = (tick, e, q)
        assert ident not in table
        table[ident] = w
        assert stamp <= w["entry"] <= w["decision"]
        assert w["entry"] >= events[e - 1]["end"]
        early = packets[e][1] and arm in "EWM"
        if early:
            assert ident in offers
            if arm == "M":
                assert w["source"] in (1, 2)
            else:
                assert w["source"] == (2 if arm == "E" else 1)
            if w["source"] == 1:
                assert w["entry"] >= due - 0.001 - EPS
        else:
            assert w["source"] == 0 and w["entry"] >= due - EPS
        assert 0 <= w["busy"] <= 2
        assert sum(t > w["decision"] + EPS for t in slots) <= w["busy"]
        if cpu_write:
            assert not w["busy"]
        if w["dest"] == 3:
            assert w["slot"] == 2 and not any(
                w[f] for f in ("submitted", "gpuStart", "gpuEnd", "until")
            )
            if w["decision"] >= due + PERIOD - EPS:
                overdue += 1
            elif w["busy"] == 2:
                busy += 1
            else:
                held += 1
            stamp = w["decision"]
            continue
        k, v = w["slot"], w["dest"]
        assert 0 <= v < 3 and w["busy"] < 2
        assert w["entry"] <= w["decision"] <= w["submitted"] <= m["drain"]
        if cpu_write:
            assert k == 2 and w["busy"] == w["gpuStart"] == w["gpuEnd"] == 0
        else:
            assert 0 <= k < 2 and slots[k] <= w["decision"] + EPS
            slots[k] = w["gpuEnd"]
            assert (
                w["decision"] <= w["gpuStart"] + EPS and w["gpuStart"] < w["gpuEnd"] <= m["drain"] + EPS
            )
        if prior[v]:
            assert max(prior[v]["until"], prior[v]["gpuEnd"]) <= w["decision"] + EPS
        prior[v] = w
        if abs(w["until"] - due - PERIOD) > EPS:
            discarded += 1
            assert early and w["until"] <= due + EPS
            assert any(
                t["tick"] == tick and t["packet"] > e and t["submitted"] == w["until"]
                for t in commands[i + 1 : i + 3]
            )
        writes.append(w)
        stamp = w["submitted"]
    assert len(writes) + busy + held + overdue == len(commands)
    expected = {(t, e, q) for t, e, q, _ in dates}
    assert expected <= set(table)
    assert set(table) - expected <= offers
    assert len(expected) == 1215
    misses = missed_contact = late_callback = saved = delayed_input = at_date = contact_at_date = 0
    ages = []
    leads = []
    times = []
    early_ages = []
    prior_callback = m["start"]
    for r, (tick, e, q, delay) in zip(callbacks, dates):
        ident = (tick, e, q)
        assert (r["tick"], r["packet"], r["q"]) == ident
        due = start + tick * PERIOD
        assert prior_callback <= r["entry"] <= m["end"] and r["entry"] >= due + delay * 1e-9 - EPS
        prior_callback = r["entry"]
        w = table[ident]
        if arm == "A":
            assert r["entry"] <= w["entry"]
        direct = packets[e][1]
        wake = r["entry"] >= due + PERIOD
        late_callback += wake
        complete = max(w["gpuEnd"], w["submitted"])
        if complete:
            assert abs(w["until"] - due - PERIOD) < EPS
        ready = bool(complete and complete <= due + PERIOD)
        ahead = bool(complete and complete <= due)
        at_date += ahead
        contact_at_date += direct and ahead
        saved += ready and wake
        misses += not ready
        missed_contact += direct and not ready
        delayed_input += direct and events[e - 1]["begin"] >= due + PERIOD
        if direct and ready:
            ages.append((complete - start - packets[e][0]) * 1000)
            leads.append((due - complete) * 1000)
            early_ages.append((events[e - 1]["begin"] - start - packets[e][0]) * 1000)
        if delay or not ready or wake:
            record = dict(
                **key,
                tick=tick,
                packet=e,
                q16=q,
                direct=int(direct),
                injected_ns=delay,
                callback_us=round((r["entry"] - due) * 1e6, 3),
                packet_us=round((events[e - 1]["begin"] - due) * 1e6, 3),
                write_us=round((w["entry"] - due) * 1e6, 3),
                ready_us=round((complete - due) * 1e6, 3) if complete else "",
                callback_miss=int(wake),
                at_date=int(ahead),
                miss=int(not ready),
            )
            if delay:
                stalled.append(record)
            if wake or not ready:
                late_rows.append(record)
    counts = power(samples, m["start"], m["end"])
    counters = states(samples, m["start"], m["end"])
    assert counts["energy_coverage"] >= 0.8
    gpu = [1.0e6 * (w["gpuEnd"] - w["gpuStart"]) for w in writes]
    elapsed = [1.0e6 * (w["submitted"] - w["entry"]) for w in writes]
    return dict(
        **key,
        phase=phase,
        attempts=len(commands),
        writes=len(writes),
        superseded=discarded,
        too_late=overdue,
        busy=busy,
        held=held,
        missed=misses,
        contact_missed=missed_contact,
        momentum_missed=misses - missed_contact,
        callback_missed=late_callback,
        ready_despite_late=saved,
        delayed_packets=delayed_input,
        at_date=at_date,
        contact_at_date=contact_at_date,
        contact_age_ms=median(ages),
        contact_p99_ms=p99(ages),
        lead_ms=median(leads),
        input_lag_p99_ms=p99(early_ages),
        cpu_ms=m["cpu_ms"],
        gpu_ms=sum(gpu) / 1000,
        p99_cpu_us=p99(elapsed),
        p99_gpu_us=p99(gpu),
        instructions=m["instructions"],
        footprint_mib=m["footprint"] / 2**20,
        peak_mib=m["peak"] / 2**20,
        process_mj=m["process_nj"] / 1e6,
        setup_cpu_ms=m["setup_cpu_ms"],
        paint_ms=m["paint_ms"],
        sample_seconds=counts["energy_seconds"],
        gpu_mw=counts["gpu_mw"],
        gpu_energy_mj=counts["gpu_mw"] * counts["energy_seconds"],
        gpu_on_pct=100 - counters["gpu_off_pct"] if counters else "",
        thermal=m["thermal"],
    )


def check(folder, reference, write):
    m = json.loads((folder / "environment.json").read_text())
    assert m["status"] == 0 and m["schedule"] == list(plan())
    assert m["sources"] == {n: sha(HERE / n) for n in SOURCES}
    assert set(m["built"]) == set(BUILDS) and all(
        len(bytes.fromhex(s)) == 32 for s in m["built"].values()
    )
    assert m["manifests"] == {n: sha(reference / n) for n in ("KIT.sha256", "CONSUME.sha256")}
    assert m["machine"] == json.loads((reference / "environment.json").read_text())["machine"]
    assert sha(folder / "normal.tape") == next(
        line.split()[0]
        for line in (reference / "CONSUME.sha256").read_text().splitlines()
        if line.endswith("  consume/normal.tape")
    )
    assert m["meter"] == sha(folder / "energy.csv")
    assert len(m["logs"]) == 48 and set(m["images"]) == set(ARMS)
    tapes = inputs(folder)
    images(folder, m, tapes["normal"], reference)
    samples = meter(folder)
    records = []
    late = []
    stalled = []
    prev = 0.0
    for name, b, phase, arm in plan():
        k = f"{name}-{b}-{arm}"
        p = folder / (k + ".log.gz")
        assert sha(p) == m["logs"][k]
        with gzip.open(p, "rt") as f:
            head = json.loads(f.readline())
        assert prev < head["start"]
        prev = head["end"]
        info = check_log(
            p, dict(scenario=name, block=b, arm=arm), phase, tapes[name], samples, late, stalled
        )
        records.append({h: round(v, 6) if isinstance(v, float) else v for h, v in info.items()})
    assert len(stalled) == 22 * 16
    summarize(folder, records, stalled, late, write, ARMS, ("AB", "AE", "AW", "BE", "BW", "EW"))


def summarize(folder, records, stalled, late, write, arms, comparisons):
    from engine.lane.motion import reconstruct
    from engine.lane.meters import energy

    reconstruct(folder, records, arms, inputs(folder), write, output, numeric)
    if arms in ("ABEW", "MBEW"):
        samples = meter(folder)
        readings = []
        for rec in records:
            group, n, k = rec["scenario"], rec["block"], rec["arm"]
            with gzip.open(folder / f"{group}-{n}-{k}.log.gz", "rt") as f:
                meta = json.loads(f.readline())
            activity = power(samples, meta["start"], meta["end"])
            readings.append(dict(scenario=group, block=n, arm=k, **activity))
        output(folder / "meters.csv", list(energy(readings, comparisons)), write)
    totals = []
    paired = []
    for name in ("normal", "stall"):
        for k in arms:
            rows = [r for r in records if r["scenario"] == name and r["arm"] == k]
            assert len(rows) == (8 if name == "normal" else 4)
            row = dict(scenario=name, arm=k)
            for item in list(rows[0])[4:]:
                v = [r[item] for r in rows]
                if item in ("p99_cpu_us", "p99_gpu_us", "thermal"):
                    row[item] = max(v)
                elif item == "gpu_mw":
                    row[item] = round(
                        sum(r["gpu_energy_mj"] for r in rows) / sum(r["sample_seconds"] for r in rows),
                        6,
                    )
                elif item == "gpu_on_pct" and "" in v:
                    row[item] = ""
                elif item == "instructions" or isinstance(v[0], float):
                    row[item] = round(median(v), 6)
                else:
                    row[item] = sum(v)
            print(
                name,
                k,
                *[
                    row[h]
                    for h in (
                        "writes",
                        "missed",
                        "contact_missed",
                        "callback_missed",
                        "ready_despite_late",
                        "contact_at_date",
                        "contact_age_ms",
                        "cpu_ms",
                        "gpu_ms",
                        "process_mj",
                        "gpu_mw",
                    )
                ],
            )
            totals.append(row)
        for a, k in comparisons:
            for h in (
                "cpu_ms",
                "gpu_ms",
                "process_mj",
                "gpu_mw",
                "gpu_energy_mj",
                "footprint_mib",
                "peak_mib",
                "instructions",
                "contact_age_ms",
                "contact_p99_ms",
            ):
                v = [[r[h] for r in records if r["scenario"] == name and r["arm"] == c] for c in (a, k)]
                pairs = list(zip(*v))
                if h == "gpu_ms" and all(x == 0 and y == 0 for x, y in pairs):
                    # Two CPU-only producers. There is no denominator for a percent change.
                    continue
                paired.append(
                    dict(
                        scenario=name,
                        control=a,
                        test=k,
                        metric=h,
                        lower=sum(y < x for x, y in pairs),
                        percent=round(median(100 * (y / x - 1) for x, y in pairs), 6),
                    )
                )
    for name, rows in (
        ("trials", records),
        ("summary", totals),
        ("paired", paired),
        ("stalls", stalled),
        ("late", late),
    ):
        output(folder / (name + ".csv"), rows, write)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, nargs="?", default=HERE / "m5")
    cli.add_argument("--reference", type=Path, default=HERE.parent / "consume" / "m5")
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    check(args.output, args.reference, args.write)
