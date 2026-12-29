"""Count each actual callback miss and independent earlier publication."""

from pathlib import Path
from statistics import median
import sys, json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as gpu
from engine.contact import package
from engine.contact.stalls import stalls
from engine.entry import response
from lab.playout.report import project
from engine.ring.report import update
from engine.views import report as audit
from engine.views.report import base, direct, host, quality, sha

ARMS = package.ARMS
PAIRS = ("FR", "FI", "FL")


def images(folder, m, tapes, reference):
    control = folder / "F.csv"
    baseline = direct.readcsv(control)
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215 and sum(q % 65536 == 0 for _, q in seq) == 801
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    assert checks["I"]["sha256"] == checks["L"]["sha256"] == checks["R"]["sha256"]
    if reference:
        ref = json.loads((reference / "environment.json").read_text())
        assert ref["machine"] == m["machine"]
        for current, prior in (("F", "F"), ("R", "R"), ("I", "R"), ("L", "R")):
            assert dict(checks[current], arm=prior) == ref["checks"][prior]
            assert checks[current]["sha256"] == sha(reference / (prior + ".csv"))
    for arm in ARMS:
        spec = checks[arm]
        path = folder / (arm + ".csv")
        assert spec["arm"] == arm and spec["origins"] == 3072 and spec["passed"]
        assert spec["sha256"] == sha(path)
        assert spec["width"] == 1531 and spec["height"] == dict(F=3074, R=1922, I=1922, L=1922)[arm]
        assert spec["last"] == checks["F"]["last"]
        actual = host.summary(path.read_bytes(), control.read_bytes())
        assert all(spec[k] == v for k, v in actual.items())
        rows = direct.readcsv(path)
        q = quality(rows, baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == spec["changed"]
        if arm == "F":
            assert 4 * 1531 * spec["height"] <= spec["storage"] <= 32 * 2**20
        if arm in "RIL":
            assert spec["buffers"] == 1
            assert not q["max_error"] and not any(int(r["different"]) for r in rows)
            assert 0 < spec["runs"] <= spec["pixels"] <= 1531 * 3072
            count = spec["buffers"]
            for item in ("solids", "batches", "runs"):
                assert 0 < spec[item] == checks["R"][item]
            assert 4 * 1531 * 1922 * count <= spec["buffer_bytes"] == checks["R"]["buffer_bytes"]
            assert spec["index_bytes"] == (
                12 * 3073
                + 8 * spec["solids"]
                + 34 * spec["batches"]
                + 12 * spec["runs"]
                + 6 * 961 * count
            )
            assert spec["storage"] == spec["buffer_bytes"] + spec["index_bytes"] <= 32 * 2**20
        yield dict(arm=arm, origins=3072, storage=spec["storage"], **q)


def check_ready(key, header, frames, events, instructions, markers):
    # Follow the actual one-owner execution order, including dropped and
    # retried updates. A newer packet invalidates an old publication.
    arm = key["arm"]
    assert (
        header["arm"] == arm and len(events) == 1129 and sum(bool(r["request"]) for r in frames) == 1215
    )
    control = arm == "F"
    banks = [(2110, 960)]
    published = None
    lease = 0.0
    misses = direct_misses = contacts = recovered = slots = expired = late = offers = hits = (
        eligible
    ) = 0
    ahead = []
    all_events = []
    publication_time = []
    callback_time = []
    ready_time = []
    used = set()
    early_stores = callback_stores = crossings = exposed = 0
    past_deadline = 0
    delivered = 0
    cursor = 0
    last = header["start"]
    for op, tick, index, identifier, q, flags, delay, hold in instructions:
        if op:
            assert delivered + 1 == index
            e = events[delivered]
            delivered += 1
            published = None
            assert e["id"] == index and last <= e["begin"] <= e["end"]
            event = header["zero"] + tick / 120000000.0
            assert e["begin"] >= event - base.EPS
            last = e["end"]
            is_direct = not flags & 1
            allowed = is_direct and e["action"] == 1 and arm in "IL" and e["begin"] >= lease
            if is_direct:
                all_events.append(1e6 * (last - e["begin"]))
            phase = ((e["begin"] - header["zero"]) * 120) % 1
            if arm != "L" or min(abs(0.5 - phase), phase, 1 - phase) > 1.0e-6:
                assert bool(e["ready"]) == (allowed and (arm == "I" or phase >= 0.5))
            if e["ready"]:
                assert allowed and e["begin"] <= e["ready"] <= last and e["q16"] == q
                update(banks, 0, e)
                early_stores += int(e["stores"])
                crossings += int(e["crossed"])
                exposed += int(e["exposed"])
                offers += 1
                published = e
                publication_time.append(1.0e6 * (last - e["begin"]))
            else:
                assert not any(e[k] for k in ("q16", "exposed", "crossed", "stores"))
            continue
        if cursor >= len(frames) or frames[cursor]["tick"] != tick:
            assert not index
            continue
        r = frames[cursor]
        cursor += 1
        assert r["request"] == index and r["accepted"] == identifier == delivered and r["q16"] == q
        assert abs(r["due"] - header["zero"] - tick / 120) < base.EPS
        assert r["entry"] >= r["due"] + delay * 1e-9 - base.EPS and r["entry"] >= last
        if hold:
            lease = r["due"] + hold * 1.0e-9
        assert abs(r["lease"] - lease) < base.EPS
        last = max(r["decision"], r["returned"])
        assert not any(r[k] for k in ("waited", "lane", "prepare1", "prepare2"))
        matches = published is not None and published["id"] == r["accepted"] and published["q16"] == q
        if r["code"] or control:
            assert not any(r[k] for k in ("backing", "stores", "exposed", "crossed", "publication"))
        else:
            assert r["backing"] == 1 and r["free"] == 3 and r["decision"] >= lease - base.EPS
            assert not any(r[k] for k in ("start", "end", "inflight", "retired"))
            assert r["publication"] == (identifier if matches else 0)
            if matches:
                assert not any(r[k] for k in ("stores", "exposed", "crossed"))
                hits += 1
            else:
                published = None
                update(banks, 0, r)
                callback_stores += int(r["stores"])
                crossings += int(r["crossed"])
                exposed += int(r["exposed"])
        if not index:
            continue
        missed = audit.missed(r)
        misses += missed
        if not is_direct:
            assert not matches
            continue
        contacts += 1
        direct_misses += missed
        past_deadline += missed and e["begin"] > r["due"] + base.PERIOD
        # At the due instant the handler has either finished, or finishes
        # before this issue checks the packet. Early results must persist at
        # least through that instant. A new write lease begins at due.
        ready = (
            matches
            and published["end"] <= r["due"] + base.PERIOD
            and (not hold or published["end"] <= r["due"])
        )
        if ready:
            assert published["end"] <= r["entry"] and published["id"] == identifier
            eligible += 1
            used.add(identifier)
            ahead.append(1000 * (r["due"] - published["end"]))
        if ready and missed:
            recovered += 1
            expired += r["code"] == 1
            slots += r["code"] == 2
            late += r["code"] == 0
        if not missed:
            callback_time.append(1e3 * (max(r["returned"], r["end"]) - event))
        if ready or not missed:
            when = published["end"] if ready else max(r["returned"], r["end"])
            ready_time.append(1e3 * (when - event))
        if key["scenario"] == "stall" and delay:
            markers.append(
                dict(
                    **key,
                    tick=tick,
                    request=index,
                    packet=identifier,
                    q16=q,
                    delay_ns=delay,
                    entry_us=1e6 * (r["entry"] - r["due"]),
                    event_us=1e6 * (e["begin"] - r["due"]),
                    offered_us=1e6 * (e["end"] - r["due"]) if matches else "",
                    code=int(r["code"]),
                    miss=int(missed),
                    ready=int(bool(ready)),
                    rescued=int(bool(ready and missed)),
                )
            )
    assert delivered == len(events) and cursor == len(frames) and contacts == 556
    assert recovered == slots + expired + late <= direct_misses <= misses
    assert len(ready_time) == contacts - direct_misses + recovered
    return dict(
        **key,
        missed=misses,
        contact=contacts,
        contact_missed=direct_misses,
        contact_after_deadline=past_deadline,
        offers=offers,
        eligible=eligible,
        unused=offers - len(used),
        hits=hits,
        recovered=recovered,
        expired=expired,
        busy=slots,
        late=late,
        remaining=misses - recovered,
        handler_p99_us=base.pct(all_events),
        publication_p99_us=base.pct(publication_time) if offers else "",
        lead_ms=median(ahead) if ahead else "",
        callback_median_ms=median(callback_time),
        ready_median_ms=median(ready_time),
        ready_p99_ms=base.pct(ready_time),
        early_stores=early_stores,
        callback_stores=callback_stores,
        crossings=crossings,
        exposed=exposed,
    )


def measured_gap():
    raw = package.HERE.parent / "ring" / "m5"
    meta = json.loads((raw / "environment.json").read_text())
    log = raw / "normal-5-R.log.gz"
    assert sha(log) == meta["logs"]["normal-5-R"]
    _, frames, events = base.read(log)
    (f,) = (r for r in frames if r["tick"] == 1534)
    assert f["code"] == 1 and f["accepted"] == 923 and f["q16"] == 1724 << 16
    assert round((f["entry"] - f["due"]) * 1e9) == 9400208
    assert [round((f["due"] - e["begin"]) * 120e6) for e in events[921:923]] == [139970, 139870]


def evidence(folder, m, tapes):
    dates = list(response.runs())
    points = {k: project(direct.readcsv(folder / (k + ".csv"))) for k in ARMS}
    first, sections, paths, results, markers = [], [], [], [], []
    for group, block, phase, k in m["schedule"]:
        key = dict(scenario=group, block=block, arm=k)
        stats = check_ready(
            key, *base.read(folder / f"{group}-{block}-{k}.log.gz"), tapes[group], markers
        )
        paths.append(response.one(folder, m, stats, points[k], key, dates, first, sections))
        results.append(stats)
    assert len(sections) == 6 * len(paths)
    data = dict(first=first, sections=sections, paths=paths)
    if m["mode"] == "time":
        measured_gap()
        extra = stalls(tapes["normal"])
        assert set(m["stalls"]) == set("RIL")
        for arm in "RIL":
            log = folder / f"stall-{arm}.log.gz"
            assert sha(log) == m["stalls"][arm]
            key = dict(scenario="stall", block=1, arm=arm)
            report, frames, events = base.read(log)
            assert report["phase"] == 0 and report["final"] == m["checks"][arm]["last"]
            results.append(check_ready(key, report, frames, events, extra, markers))
        assert len(markers) == 3 * sum(bool(r[6]) for r in extra)
        data.update(stalls=markers)
    data.update(contact=results)
    return data


if __name__ == "__main__":
    audit.cli(
        package.HERE,
        kit=package,
        verify_images=images,
        trajectory=package.trajectory,
        readers="",
        writers="RIL",
        pairs=PAIRS,
        extra=gpu.control.score,
        reference_root=package.HERE.parent / "ring",
        patched="RIL",
        check_patches=evidence,
    )
