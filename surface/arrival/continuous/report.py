"""Rebuild continuous timing, paired costs, late submissions and all scored stops."""

from pathlib import Path
import argparse, csv, gzip, json, sys
from statistics import median
from tempfile import TemporaryDirectory
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.continuous import collect
from surface.arrival.cost.report import overruns
from surface.arrival.guarded import package
from surface.arrival.power import report as power
from surface.center import report as core
from surface.relay.packets import script, simple
from surface.tile.search import sha

HERE = Path(__file__).resolve().parent
SCORED = (245, 560, 812, 1129)
COUNTERS = (
    "cpu_ms",
    "gpu_ms",
    "process_mj",
    "end_mib",
    "peak_mib",
    "gpu_mw",
    "gpu_mj",
    "cpu_with_setup_ms",
    "gpu_with_paint_ms",
)
FOUR = ("cpu_ms", "gpu_ms", "end_mib", "gpu_mw")


def log(path):
    with gzip.open(path, "rt") as f:
        return list(csv.DictReader(f))


def tape(file):
    header, *rows = file.read_text().splitlines()
    n, duration = header.split()
    assert int(n) == len(rows) == 1215
    steps = []
    for text in rows:
        due, *parts = text.split()
        q, tick, idx, stamp, target, flags, pause, action = map(int, parts)
        assert abs(float(due) - (tick - 10) / 120) < 1e-9
        steps.append((tick, q, (idx, stamp, target, flags, pause), action))
    return float(duration), steps


def events(folder, trial, sequence, packets, targets, planned, ends):
    arm, b = trial["arm"], trial["block"]
    name = f"{arm}-{b}"
    meta = json.loads((folder / f"{name}.json").read_text())
    p = folder / f"events-{name}.csv.gz"
    assert sha(p) == meta["event_sha256"]
    receipts = log(p)
    records = log(folder / f"{name}.csv.gz")
    assert len(receipts) == len(packets) == 1129 and len(records) == 1215
    zero = meta["ticks"] / meta["rate"] - 10 / 120
    last = meta["begin"]
    prior = 0
    callbacks = contacts = 0
    costs = []
    direct = []
    early = []
    first = {}
    found = []
    for sample, (tick, q, packet, action) in zip(records, sequence[1]):
        ident, stamp, target, flags, pause = packet
        assert not pause and packets[ident - 1][1:] == (stamp, target, flags)
        assert int(sample["accepted"]) == ident and int(sample["q16"]) == q
        scheduled = arm == "R" and action == 2 and tick not in package.CALLBACK_INSTALLS
        if scheduled:
            assert targets[ident] == tick
        while prior < ident:
            r = receipts[prior]
            due, _, _, bits = packets[prior]
            prior += 1
            contact = not bits & 1
            install = scheduled and prior == ident
            assert (int(r["id"]), int(r["due_us"])) == (prior, due)
            assert due * 120 <= tick * 1000000 and int(r["action"]) == (2 if install else int(contact))
            assert int(r["planned_tick"]) == (tick if install else 0)
            a, z = float(r["arrive"]), float(r["returned"])
            assert last <= a <= z <= float(sample["arrive"])
            last = z
            costs.append((z - a) * 1e6)
            contacts += contact
            if install:
                assert not contact and tick / 120 - due / 1e6 >= 0.001
                early.append((zero + tick / 120 - z) * 1e6)
        assert prior == ident and (prior == len(packets) or packets[prior][0] * 120 > tick * 1000000)
        assert last <= float(sample["arrive"])
        last = float(sample["returned"])
        expect = action if flags & 1 and not scheduled else 0
        assert int(sample["action"]) == expect
        callbacks += bool(expect)
        if action == 2:
            assert arm == "R"
            z = last if not scheduled else float(receipts[ident - 1]["returned"])
            layer = float(sample["layer"])
            if not scheduled:
                z = layer
            planned.append(
                dict(
                    block=b,
                    packet=ident,
                    tick=tick,
                    source="receipt" if scheduled else "callback",
                    lead_us=(zero + tick / 120 - z) * 1e6,
                )
            )
        completed = float(sample["ca_end"])
        if not flags & 1:
            direct.append(((completed - zero) - packets[ident - 1][0] / 1e6) * 1e6)
        if ident in SCORED:
            assert flags & 5 == 5
            first.setdefault(ident, completed)
            if q == target and ident not in found:
                found.append(ident)
                ends.append(
                    dict(
                        block=b,
                        arm=arm,
                        leg=SCORED.index(ident) + 1,
                        packet=ident,
                        tick=tick,
                        q16=q,
                        first_ms=(first[ident] - zero - stamp / 1e6) * 1000,
                        exact_ms=(completed - zero - stamp / 1e6) * 1000,
                        scheduled_ms=(tick / 120 - stamp / 1e6) * 1000,
                        completion_ms=(completed - zero - tick / 120) * 1000,
                    )
                )
    assert tuple(found) == SCORED
    assert (prior, contacts, len(direct), callbacks, len(early)) == (
        1129,
        796,
        556,
        397 if arm == "R" else 659,
        25 if arm == "R" else 0,
    )
    trial.update(
        events=prior,
        contacts=contacts,
        callbacks=callbacks,
        event_p99_us=core.quantile(costs, 0.99),
        event_ms=sum(costs) / 1000,
        contact_p50_us=core.quantile(direct, 0.5),
        contact_p99_us=core.quantile(direct, 0.99),
        installed=len(early),
        returned_early=sum(x > 0 for x in early),
        early_ms=sum(x >= 1000 for x in early),
        min_lead_us=min(early) if early else None,
    )


def comparisons(rows):
    pairs = []
    totals = []
    g = {}
    for k in "SR":
        v = g[k] = [r for r in rows if r["arm"] == k]
        assert len(v) == 16 and [r["block"] for r in v] == list(range(1, 17))

        def add(name):
            return sum(r[name] for r in v)

        def p50(name):
            return median(r[name] for r in v)

        def peak(name):
            return max(r[name] for r in v)

        m = {
            k: p50(k)
            for k in (
                *COUNTERS,
                "elapsed_p99_us",
                "gpu_p99_us",
                "due_p99_us",
                "contact_p50_us",
                "contact_p99_us",
            )
        }
        totals.append(
            dict(
                arm=k,
                requests=add("frames"),
                late=add("past_period"),
                waits=add("reuse_waits"),
                worst_cpu_us=peak("elapsed_p99_us"),
                worst_gpu_us=peak("gpu_p99_us"),
                below_cpu=sum(r["elapsed_p99_us"] < 300 for r in v),
                below_gpu=sum(r["gpu_p99_us"] < 500 for r in v),
                seconds=add("seconds"),
                gpu_j=add("gpu_mj") / 1000,
                pooled_mw=add("gpu_mj") / add("seconds"),
                installed=add("installed"),
                early=add("returned_early"),
                early_ms=add("early_ms"),
                **m,
            )
        )
    for i, (s, r) in enumerate(zip(g["S"], g["R"])):
        assert s["phase"] == r["phase"] and s["block"] == r["block"]
        four = all(r[k] < s[k] for k in FOUR)
        pairs.append(
            dict(
                block=i + 1,
                phase=s["phase"],
                first="S" if s["index"] < r["index"] else "R",
                late_s=s["past_period"],
                late_g=r["past_period"],
                delta_mw=r["gpu_mw"] - s["gpu_mw"],
                four=int(four),
                with_cadence=int(four and r["past_period"] <= s["past_period"]),
                **{k: 100 * (r[k] / s[k] - 1) for k in COUNTERS},
            )
        )
    assert all(
        sum(t["first"] == f and t["phase"] == i for t in pairs) == 1 for f in "SR" for i in range(8)
    )

    def med(key):
        return median(r[key] for r in pairs)

    def count(key):
        return sum(r[key] for r in pairs)

    def ordered(f):
        return median(r["delta_mw"] for r in pairs if r["first"] == f)

    lower = sum(r["gpu_mj"] < 0 for r in pairs)
    pooled = totals[1]["pooled_mw"] - totals[0]["pooled_mw"]
    ok = (
        lower >= 13
        and pooled < 0
        and max(ordered("S"), ordered("R")) < 0
        and max(med(k) for k in FOUR) < 0
    )
    timing = (
        totals[1]["late"] < 0.001 * totals[1]["requests"]
        and totals[1]["below_cpu"] == totals[1]["below_gpu"] == 16
    )
    result = dict(
        four=count("four"),
        no_more_late=count("with_cadence"),
        lower_energy=lower,
        s_first_mw=ordered("S"),
        g_first_mw=ordered("R"),
        pooled_mw=pooled,
        cost_pass=int(ok),
        timing_pass=int(timing),
        **{k: med(k) for k in COUNTERS},
    )
    return {"summary.csv": totals, "paired.csv": pairs, "decision.csv": [result]}


def verify(folder, ref, base=None, write=False, archive=False):
    cfg = json.loads((folder / "environment.json").read_text())
    meta, _, images, _, targets = power.read(ref, base, guarded=package)
    assert not meta["probe"] and cfg["reference"] == sha(ref / "environment.json")
    assert cfg["runner"] == sha(HERE / "collect.py") and cfg["source"] == meta["source"]
    assert cfg["os"] == meta["os"] and cfg["device"] == meta["machine"]
    assert (
        cfg["seed"] == collect.SEED
        and not cfg["status"]
        and cfg["energy"] == sha(folder / "energy.csv")
    )
    assert len(bytes.fromhex(cfg["meter"])) == 32
    assert type(cfg["probe"]) == bool and not (archive and cfg["probe"])
    scheduled = list(collect.schedule())[: 2 if cfg["probe"] else 32]
    assert cfg["order"] == [list(v) for v in scheduled]
    tapes = {a: tape(ref / f"input-{a}.txt") for a in "SR"}
    positions = {a: simple(t) for a, t in tapes.items()}
    assert positions["S"] == positions["R"]
    pictures = {a: images["images"][a] for a in "SR"}
    assert cfg["images"] == {k: v["last"] for k, v in pictures.items()}
    raw = core.meter(folder)
    packets = script("continuous")
    prior = 0
    rows, planned, ends, delays = [], [], [], []
    for i, (b, a, phase) in enumerate(scheduled, 1):
        trial, prior = core.trial(folder, i, b, a, phase, positions, raw, pictures, prior, phases=8)
        events(folder, trial, tapes[a], packets, targets, planned, ends)
        rows.append(trial)
        delays.extend(overruns(folder, tapes[a], trial))
    assert len(planned) == len(scheduled) * 13 and len(ends) == 4 * len(rows)
    assert len(delays) == sum(r["past_period"] for r in rows)
    print(
        cfg["device"],
        len(rows),
        "launches",
        len(ends),
        "stops",
        len(delays),
        "late, thermal",
        dict(Counter(r["thermal"] for r in rows)),
    )
    if cfg["probe"]:
        assert not write
        return
    tables = {"trials.csv": rows, "installs.csv": planned, "ends.csv": ends, **comparisons(rows)}
    if delays:
        tables["overruns.csv"] = delays
    with TemporaryDirectory() as d:
        for name, values in tables.items():
            path = Path(d) / name
            core.write_table(path, values)
            if write:
                (folder / name).write_bytes(path.read_bytes())
            else:
                assert path.read_bytes() == (folder / name).read_bytes(), name
    print(tables["decision.csv"][0])


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Use assertions.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?")
    p.add_argument("--reference", type=Path, help="Matching guarded power results")
    p.add_argument("--base", type=Path, help="Matching original uninterrupted event results")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    if a.folder:
        if not a.reference:
            p.error("Pass the prior guarded power results with --reference.")
        verify(a.folder, a.reference, a.base, a.write)
    else:
        assert not a.reference and not a.base
        for chip in ("m4", "m5"):
            verify(HERE / chip, package.HERE / chip, write=a.write, archive=True)
