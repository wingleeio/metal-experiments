"""Verify both viewport contracts, actual GPU work, handoff time and energy."""

from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lab.recordings import recorded_chips
from engine.views import package
from engine.views.package import HERE, digest, sha
from surface.arrival.direct import host, report as direct
from surface.arrival.phase import cover, compare
from surface.arrival.admission import report as base, schedule
from surface.bands.run import quality
from surface.center.report import meter, power, states, union

ARMS = "FVDC"
PAIRS = ("FV", "DC", "FC")
EXTRA = (
    *direct.EXTRA,
    "commands",
    "draws",
    "cpu_with_setup_ms",
    "gpu_with_paint_ms",
    "contact_ready_p99_us",
    "exact_max_ms",
    "active_gpu_pct",
)
ENDS = (245, 560, 812, 1129)
SUMS = (
    "commands",
    "draws",
    "views",
    "ready_on_lease",
    "immediate_expired",
    "integer_missed",
    "fractional_missed",
    "handoff_late",
    "contact_missed",
)


def ordering(arms=ARMS):
    names = dict(zip("NFDX", arms))
    for group, j, phase, label in host.ordering():
        yield group, j, phase, names[label]


def sources(folder, m, build, tapes, kit=package, headers=(), materials=None):
    name = kit.HERE.name
    manifest = folder / f"{name.upper()}.sha256"
    assert sha(manifest) == m["inputs"][manifest.name]
    hashes = {}
    for row in manifest.read_text().splitlines():
        code, entry = row.split("  ", 1)
        assert entry not in hashes and len(bytes.fromhex(code)) == 32
        hashes[entry] = code
    shader = hashes.pop(f"{name}/direct.metallib")
    if materials is None:
        materials = kit.files()
    assert hashes == {k: digest(v) for k, v in materials.items()}
    # Some final clients are composed from previously checked source
    # patches. Rebuild the client from exactly the packaged patch bytes.
    client = build / "verified-client.patch"
    client.write_bytes(materials[f"{name}/client.patch"])
    direct.sources(
        m,
        folder,
        build,
        tapes,
        package.component,
        "component",
        extension=(name, shader, client, *headers),
    )
    assert len(bytes.fromhex(m["inputs"][f"build/{name}/check"])) == 32


def images(folder, m, tapes, reference):
    baseline = folder / "F.csv"
    if reference:
        assert sha(baseline) == sha(reference / "F.csv")
    data = direct.readcsv(baseline)
    stream = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(stream) == 1215 and sum(not q % 65536 for _, q in stream) == 703
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    for k in ARMS:
        path = folder / f"{k}.csv"
        a = checks[k]
        assert a["arm"] == k and a["sha256"] == sha(path)
        assert a["origins"] == 3072 and a["passed"] and a["last"] == checks["F"]["last"]
        assert (a["width"], a["height"]) == (1531, 4032 if k in "VC" else 3074)
        assert 4 * a["width"] * a["height"] <= a["storage"] <= 32 * 2**20
        if k in "DC":
            src = checks[{"D": "F", "C": "V"}[k]]
            assert a["sha256"] == src["sha256"] and a["storage"] == src["storage"]
        q = quality(direct.readcsv(path), data, stream, 1531, 961)
        summary = host.summary(path.read_bytes(), baseline.read_bytes())
        assert all(a[name] == v for name, v in summary.items())
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == a["changed"]
        yield dict(arm=k, origins=a["origins"], storage=a["storage"], **q)


def ready(r):
    return max(r["returned"], r["end"])


def missed(r):
    return bool(r["code"]) or ready(r) > r["due"] + base.PERIOD


def details(folder, row, tape, energy, ends, late, readers, writers, preview="", patched=""):
    group, n, k = map(row.get, ("scenario", "block", "arm"))
    ident = dict(scenario=group, block=n, arm=k)
    m, attempts, events = base.read(folder / f"{group}-{n}-{k}.log.gz")
    receipts = {i: (t, q, flags) for op, _, i, t, q, flags, _, _ in tape if op}
    assert len(receipts) == len(events)
    wanted = [r for r in attempts if r["request"]]
    done = [r for r in attempts if not r["code"]]
    commands = [r for r in done if r["end"]]
    views = [r for r in done if not r["end"]]
    assert len(commands) + len(views) == row["submitted"]
    for r in done:
        hit = k in preview and bool(r["lane"])
        assert (k in patched or (k in readers and not r["q16"] % 65536) or hit) == (r["end"] == 0.0)
    assert union((r["start"], r["end"]) for r in commands) * 1000 == row["gpu_ms"]
    assert sum(map(missed, wanted)) == row["missed"]
    assert all(r["code"] in (0, 1, 2) for r in attempts)
    assert sum(not r["q16"] % 65536 for r in wanted) == sum(
        not instr[4] % 65536 for instr in tape if not instr[0] and instr[2]
    )
    for r in wanted:
        if not missed(r):
            continue
        date = r["due"]

        def lag(key):
            return (r[key] - date) * 1.0e6 if r[key] else ""

        cause = (
            "expired"
            if r["code"] == 1
            else "resources"
            if r["code"] == 2
            else "return"
            if r["returned"] > date + base.PERIOD
            else "queue"
            if r["start"] > date + base.PERIOD
            else "gpu"
        )
        late.append(
            dict(
                **ident,
                request=int(r["request"]),
                tick=int(r["tick"]),
                q16=int(r["q16"]),
                cause=cause,
                entry_us=lag("entry"),
                decision_us=lag("decision"),
                return_us=lag("returned"),
                start_us=lag("start"),
                end_us=lag("end"),
            )
        )
    contact = [r for r in wanted if not receipts[int(r["accepted"])][2] & 1]
    assert len(contact) == 556
    age = [
        (ready(r) - m["zero"] - receipts[int(r["accepted"])][0] * 1.0e-6) * 1.0e6
        for r in contact
        if not r["code"]
    ]
    assert min(age) > 0
    exact = []
    for leg, idx in enumerate(ENDS, 1):
        event, q, flags = receipts[idx]
        assert flags & 5 == 5 and not (q & 65535)
        t0 = m["zero"] + event * 1.0e-6
        scheduled = next(r for r in wanted if r["accepted"] == idx and r["q16"] == q)
        seen = [r for r in done if r["accepted"] == idx]
        finished = min((r for r in seen if r["q16"] == q), key=ready)
        first = min(map(ready, seen))
        arrival = ready(finished)
        assert arrival >= first >= t0 - base.EPS
        exact.append(1000 * (arrival - t0))
        ends.append(
            dict(
                **ident,
                leg=leg,
                packet=idx,
                tick=int(scheduled["tick"]),
                q16=q,
                scheduled_ms=1000 * (scheduled["due"] - t0),
                first_ms=1000 * (first - t0),
                exact_ms=exact[-1],
                finish_us=1.0e6 * (arrival - scheduled["due"]),
                miss=int(missed(scheduled)),
                recovery_ticks=int(finished["tick"] - scheduled["tick"]),
                command=int(bool(finished["end"])),
            )
        )
    counters = power(energy, m["start"], m["end"])
    assert counters["gpu_mw"] == row["gpu_mw"]
    residency = states(energy, m["start"], m["end"])
    row.update(
        commands=len(commands),
        views=len(views),
        draws=0
        if k in writers
        else len(commands) + sum(k == "D" or (k == "C" and bool(r["q16"] % 65536)) for r in commands),
        ready_on_lease=sum(r["decision"] < r["lease"] and not missed(r) for r in views if r["request"]),
        immediate_expired=sum(r["code"] == 1 and not r["q16"] % 65536 for r in wanted),
        integer_missed=sum(missed(r) and not r["q16"] % 65536 for r in wanted),
        fractional_missed=sum(missed(r) and bool(r["q16"] % 65536) for r in wanted),
        handoff_late=sum(not r["code"] and r["returned"] > r["due"] + base.PERIOD for r in wanted),
        view_p99_us=base.pct([(r["returned"] - r["entry"]) * 1e6 for r in views]),
        view_due_p99_us=base.pct([(r["returned"] - r["due"]) * 1e6 for r in views]),
        command_p99_us=base.pct([(r["returned"] - r["entry"]) * 1e6 for r in commands]),
        contact_missed=sum(map(missed, contact)),
        contact_ready_p50_us=median(age),
        contact_ready_p99_us=base.pct(age),
        exact_max_ms=max(exact),
        exact_median_ms=median(exact),
        active_gpu_pct=100.0 - residency["gpu_off_pct"] if residency else None,
        cpu_with_setup_ms=row["cpu_ms"] + row["setup_cpu_ms"],
        gpu_with_paint_ms=row["gpu_ms"] + row["paint_ms"],
        measured_gpu_mj=counters["gpu_mw"] * counters["energy_seconds"],
        measured_seconds=counters["energy_seconds"],
    )
    assert row["integer_missed"] + row["fractional_missed"] == row["missed"]


def summary(trials, arms):
    for r in base.totals(trials, arms):
        group = [x for x in trials if (x["arm"], x["scenario"]) == (r["arm"], r["scenario"])]
        for k in SUMS:
            r[k] = sum(x[k] for x in group)
        r.update(
            max_submit_p99_us=max(x["through_submit_p99_us"] for x in group),
            max_gpu_p99_us=max(x["gpu_p99_us"] for x in group),
            exact_max_ms=max(x["exact_max_ms"] for x in group),
            actual_pooled_mw=sum(x["measured_gpu_mj"] for x in group)
            / sum(x["measured_seconds"] for x in group),
        )
        r["timing"] = int(
            r["missed"] * 1000 < r["requests"]
            and r["max_submit_p99_us"] < 300
            and r["max_gpu_p99_us"] < 500
            and r["waits"] == 0
        )
        yield r


def check(
    folder,
    write=False,
    reference=None,
    *,
    kit=package,
    headers=(),
    verify_images=images,
    pairs=PAIRS,
    trajectory=None,
    readers="V",
    writers="",
    extra=None,
    preview="",
    check_preview=None,
    patched="",
    check_patches=None,
    unpainted="",
):
    m = json.loads((folder / "environment.json").read_bytes())
    with TemporaryDirectory() as d:
        b = Path(d) / "clock"
        points, tapes = schedule.tape(cover.compile_owner(b, "G"))
        original = tapes
        materials = None
        if trajectory is not None:
            points, tapes, materials = trajectory(b, original)
        sources(folder, m, b, original, kit, headers, materials)
    data = {"pixels": list(verify_images(folder, m, tapes, reference))}
    assert bool(preview) == bool(check_preview)
    if m["mode"] != "audit":
        if preview:
            data.update(check_preview(folder, m, tapes))
        if check_patches:
            data.update(check_patches(folder, m, tapes))
        trials = list(
            direct.trials(
                folder,
                m,
                points,
                tapes,
                lambda: ordering(kit.ARMS),
                unpainted,
                view_arm=readers,
                precalculated=preview,
                patched=patched,
            )
        )
        energy = meter(folder)
        ends, late = [], []
        for row in trials:
            details(
                folder,
                row,
                tapes[row["scenario"]],
                energy,
                ends,
                late,
                readers,
                writers,
                preview,
                patched,
            )
        # State ticks and measured energy are independent channels. If an
        # interval has no residency, leave that trial and its aggregate blank.
        # Never estimate a missing tick or drop a timing or energy interval.
        unknown = {(t["scenario"], t["arm"]) for t in trials if t["active_gpu_pct"] is None}
        if unknown:
            for t in trials:
                if t["active_gpu_pct"] is None:
                    t["active_gpu_pct"] = float("nan")
        data.update(
            trials=trials,
            ends=ends,
            late=late,
            summary=list(summary(trials, kit.ARMS)),
            differences=list(base.differences(trials, pairs, EXTRA)),
        )
        if unknown:
            for t in trials:
                if t["active_gpu_pct"] != t["active_gpu_pct"]:
                    t["active_gpu_pct"] = ""
            for t in data["summary"]:
                if (t["scenario"], t["arm"]) in unknown:
                    t["active_gpu_pct"] = ""
            data["differences"] = [
                t
                for t in data["differences"]
                if t["metric"] != "active_gpu_pct"
                or all((t["scenario"], t[k]) not in unknown for k in ("reference", "arm"))
            ]
        if m["mode"] == "time":
            data["paired"] = list(direct.pairs(trials, pairs))
            if extra is not None:
                data.update(extra(trials, data["paired"], data["summary"]))
        for r in data["summary"]:
            print(
                m["machine"],
                r["scenario"],
                r["arm"],
                r["missed"],
                "missed",
                r["commands"],
                "commands",
                *(f"{k} {r[k]:.2f}" for k in ("cpu_ms", "gpu_ms", "end_mib", "gpu_mw", "exact_max_ms")),
            )
    if patched and m["mode"] != "audit":
        # An empty interval list has zero total duration but no percentile.
        for group in ("summary", "trials"):
            for row in data[group]:
                if row["arm"] not in patched:
                    continue
                assert not row["commands"] and not row["gpu_ms"]
                for key in ("gpu_p99_us", "command_p99_us", "max_gpu_p99_us"):
                    if key in row:
                        row[key] = ""
        data["differences"] = [
            r
            for r in data["differences"]
            if not (r["arm"] in patched and r["metric"] in ("gpu_p99_us", "command_p99_us"))
        ]
    for k, rows in data.items():
        compare.table(folder / f"{k}.csv", rows, write)
    print("Checked", m["machine"], m["mode"])


def cli(here, reference_root=None, **options):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?")
    p.add_argument("--reference", type=Path)
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("Use assertions")
    if a.folder:
        check(a.folder.resolve(), a.write, a.reference, **options)
    else:
        assert not a.write and not a.reference
        for k in recorded_chips(here.name):
            check(here / k, False, (reference_root or here.parent) / k, **options)


if __name__ == "__main__":
    cli(HERE)
