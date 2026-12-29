"""Audit exact ring layout, wraps, leases, deadlines, late fractions, work and setup."""

from pathlib import Path
from statistics import median
import sys, json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as gpu
from engine.ring import package
from engine.entry import response
from engine.views import report as audit
from engine.views.report import base, direct, host, quality, sha
from lab.playout.report import project

ARMS = package.ARMS
PAIRS = ("FS", "FR", "FD")


def images(folder, m, tapes, reference):
    control = folder / "F.csv"
    baseline = direct.readcsv(control)
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215 and sum(q % 65536 == 0 for _, q in seq) == 801
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    assert checks["S"]["sha256"] == checks["D"]["sha256"] == checks["R"]["sha256"]
    if reference:
        ref = json.loads((reference / "environment.json").read_text())
        assert ref["machine"] == m["machine"]
        for k in "FS":
            assert checks[k] == ref["checks"][k]
            assert checks[k]["sha256"] == sha(reference / (k + ".csv"))
    for arm in ARMS:
        spec = checks[arm]
        path = folder / (arm + ".csv")
        assert spec["arm"] == arm and spec["origins"] == 3072 and spec["passed"]
        assert spec["sha256"] == sha(path)
        assert spec["width"] == 1531 and spec["height"] == dict(F=3074, S=4032, R=1922, D=1922)[arm]
        assert spec["last"] == checks["F"]["last"]
        actual = host.summary(path.read_bytes(), control.read_bytes())
        assert all(spec[k] == v for k, v in actual.items())
        rows = direct.readcsv(path)
        q = quality(rows, baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == spec["changed"]
        if arm in "SRD":
            assert spec["buffers"] == 1 + (arm == "D")
            assert not q["max_error"] and not any(int(r["different"]) for r in rows)
            assert spec["pixels"] == checks["S"]["pixels"] <= 1531 * 3072
            assert 0 < spec["runs"] <= spec["pixels"]
        if arm == "S":
            assert spec["index_bytes"] == 4 * 3073 + 2 * 4032 + 12 * spec["runs"] <= 8 * 2**20
            assert 4 * 1531 * 4032 <= spec["storage"] - spec["index_bytes"] <= 32 * 2**20
        if arm in "RD":
            count = spec["buffers"]
            for item in ("solids", "batches", "runs"):
                assert 0 < spec[item] == checks["R"][item]
            assert (
                4 * 1531 * 1922 * count <= spec["buffer_bytes"] == count * checks["R"]["buffer_bytes"]
            )
            assert spec["index_bytes"] == (
                12 * 3073
                + 8 * spec["solids"]
                + 34 * spec["batches"]
                + 12 * spec["runs"]
                + 6 * 961 * count
            )
            assert spec["storage"] == spec["buffer_bytes"] + spec["index_bytes"] <= 32 * 2**20
        yield dict(arm=arm, origins=3072, storage=spec["storage"], **q)


def update(banks, slot, r):
    prior, start = banks[slot]
    top = (2111 - (int(r["q16"]) + 65535) // 65536) % 3072
    d = top - prior
    if abs(d) > 1536:
        d += 3072 if d < 0 else -3072
    assert r["crossed"] == int(not (0 <= start + d < 961))
    assert r["exposed"] == min(abs(d), 961)
    assert 0 <= r["stores"] - 3062 * r["exposed"] <= 1531 * 961
    banks[slot] = top, (start + d) % 961


def evidence(folder, m, tapes, *, arms=ARMS, full="F", dual="D", consumer=False):
    data = {}
    dates = list(response.runs())
    assert len(dates) == 6
    points = {k: project(direct.readcsv(folder / (k + ".csv"))) for k in arms}
    first = []
    sections = []
    paths = []
    patches = []
    for group, block, phase, k in m["schedule"]:
        key = dict(scenario=group, block=block, arm=k)
        stats = m["checks"][k]
        file = folder / f"{group}-{block}-{k}.log.gz"
        log, frames, events = base.read(file)
        misses = sum(audit.missed(r) for r in frames if r["request"])
        paths.append(
            response.one(folder, m, {"missed": misses}, points[k], key, dates, first, sections)
        )
        admitted = []
        # After 16 alternating warmups the last half-row is on the
        # sole bank or the odd bank. The even bank of D is at zero.
        banks = [(2111, 0), (2110, 960)] if k in dual else [(2110, 960)]
        for r in frames:
            assert not any(r[h] for h in ("lane", "prepare1", "prepare2"))
            if consumer and not r["code"]:
                assert r["slot"] in (0, 1) and r["end"] >= r["start"] > 0
                assert int(r["free"]) & (1 << int(r["slot"]))
                assert r["inflight"] in (1, 2)
            if k in full or r["code"]:
                assert not any(r[h] for h in ("backing", "stores", "exposed", "crossed"))
                continue
            if not consumer:
                assert not any(r[h] for h in ("end", "start", "inflight", "retired"))
                assert r["free"] == 3
            assert r["slot"] in (0, 1) and r["backing"] == 1 + (r["slot"] if k in dual else 0)
            assert r["decision"] >= r["lease"] - base.EPS
            assert r["stores"] == int(r["stores"]) and r["stores"] >= 0
            if k == "S":
                assert r["stores"] <= stats["pixels"] and not r["exposed"] and not r["crossed"]
            else:
                update(banks, int(r["backing"]) - 1, r)
            admitted.append(r)
        if k in full:
            continue
        assert admitted
        changed = [r for r in admitted if r["stores"]]
        assert changed
        fractional = [r for r in changed if r["q16"] % 65536]
        total = int(sum(r["stores"] for r in changed))
        wraps = [r for r in admitted if r["crossed"]]
        new_rows = [r for r in admitted if r["exposed"]]
        if k != "S":
            assert wraps and new_rows
        assert total > 0

        def elapsed(xs):
            return [(r["returned"] - r["entry"]) * 1.0e6 for r in xs]

        patches.append(
            dict(
                **key,
                admitted=len(admitted),
                changed=len(changed),
                restores=len(changed) - len(fractional),
                stores=total,
                share_pct=100 * total / (1531 * 961 * len(admitted)),
                max_stores=int(max(r["stores"] for r in changed)),
                changed_median_us=median(elapsed(changed)),
                changed_p99_us=base.pct(elapsed(changed)),
                changed_max_us=max(elapsed(changed)),
                fraction_p99_us=base.pct(elapsed(fractional)),
                exposed=sum(int(r["exposed"]) for r in new_rows),
                exposures=len(new_rows),
                crossings=len(wraps),
                cross_misses=sum(audit.missed(r) for r in wraps),
                cross_max_us=max(elapsed(wraps), default=""),
                expose_p99_us=base.pct(elapsed(new_rows)) if new_rows else "",
            )
        )
    assert len(sections) == 6 * len(paths) and len(patches) * 4 == len(paths) * (4 - len(full))
    data.update(patches=patches, first=first, sections=sections, paths=paths)
    return data


if __name__ == "__main__":
    audit.cli(
        package.HERE,
        kit=package,
        verify_images=images,
        trajectory=package.trajectory,
        readers="",
        writers="SRD",
        pairs=PAIRS,
        extra=gpu.control.score,
        reference_root=package.HERE.parent / "edges",
        patched="SRD",
        check_patches=evidence,
    )
