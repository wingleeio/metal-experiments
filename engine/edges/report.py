"""Audit exact edge filtering, leases, deadlines, late fractions, work and setup."""

from pathlib import Path
from functools import partial
from statistics import median
import sys, json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as gpu
from engine.edges import package
from engine.entry import response
from engine.views import report as audit
from engine.views.report import base, direct, host, quality, sha
from lab.playout.report import project

ARMS = package.ARMS
PAIRS = ("FA", "FS", "AS", "FD", "AD")


def images(folder, m, tapes, reference):
    control = folder / "F.csv"
    baseline = direct.readcsv(control)
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215 and sum(q % 65536 == 0 for _, q in seq) == 801
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    assert checks["S"]["sha256"] == checks["D"]["sha256"]
    if reference:
        ref = json.loads((reference / "environment.json").read_text())
        assert ref["machine"] == m["machine"]
        for k in "FA":
            assert checks[k] == ref["checks"][k]
            assert checks[k]["sha256"] == sha(reference / (k + ".csv"))
    for arm in ARMS:
        spec = checks[arm]
        path = folder / (arm + ".csv")
        assert spec["arm"] == arm and spec["origins"] == 3072 and spec["passed"]
        assert spec["sha256"] == sha(path)
        assert spec["width"] == 1531 and spec["height"] == (3074 if arm == "F" else 4032)
        assert spec["last"] == checks["F"]["last"]
        actual = host.summary(path.read_bytes(), control.read_bytes())
        assert all(spec[k] == v for k, v in actual.items())
        rows = direct.readcsv(path)
        q = quality(rows, baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == spec["changed"]
        if arm in "SD":
            count = 1 + (arm == "D")
            assert spec["buffers"] == count and spec["pixels"] == checks["S"]["pixels"]
            assert 0 < spec["runs"] == checks["S"]["runs"] <= spec["pixels"] <= 1531 * 3072
            assert spec["index_bytes"] == 4 * 3073 + 2 * 4032 * count + 12 * spec["runs"] <= 8 * 2**20
            backing = checks["S"]["storage"] - checks["S"]["index_bytes"]
            assert 4 * 1531 * 4032 <= backing <= 32 * 2**20
            assert spec["storage"] == backing * count + spec["index_bytes"]
            assert not q["max_error"] and not any(int(r["different"]) for r in rows)
            # Independent projection across a switch from the GPU or back.
            other = direct.readcsv(folder / "A.csv")
            for x, y in ((rows, other), (other, rows)):
                a, b = project(x), project(y)
                for (_, q0), (_, q1) in zip(seq, seq[1:]):
                    dy = (b[q1][0] - a[q0][0] + 1536) % 3072 - 1536
                    nominal = ((q1 - q0) / 65536.0 + 1536) % 3072 - 1536
                    if nominal:
                        assert a[q0][1] != b[q1][1] and dy * nominal > 0
                    else:
                        assert a[q0][1] == b[q1][1]
        yield dict(arm=arm, origins=3072, storage=spec["storage"], **q)


def evidence(folder, m, tapes):
    data = gpu.price(
        folder, m, tapes, dict(F=0, A=1, S=0, D=0), True, partial(package.motion.generate, mode="carry")
    )
    dates = list(response.runs())
    assert len(dates) == 6
    points = {k: project(direct.readcsv(folder / (k + ".csv"))) for k in ARMS}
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
        for r in frames:
            if k in "FA" or r["code"]:
                assert not r["backing"] and not r["stores"]
                continue
            assert not any(
                r[h] for h in ("lane", "prepare1", "prepare2", "end", "start", "inflight", "retired")
            )
            assert r["slot"] in (0, 1) and r["backing"] == 1 + (r["slot"] if k == "D" else 0)
            assert r["free"] == 3 and r["decision"] >= r["lease"] - base.EPS
            assert r["stores"] == int(r["stores"]) and 0 <= r["stores"] <= stats["pixels"]
            admitted.append(r)
        if k in "FA":
            continue
        assert admitted
        changed = [r for r in admitted if r["stores"]]
        assert changed
        fractional = [r for r in changed if r["q16"] % 65536]
        total = int(sum(r["stores"] for r in changed))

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
            )
        )
    assert len(sections) == 6 * len(paths) and len(patches) * 2 == len(paths)
    data.update(patches=patches, first=first, sections=sections, paths=paths)
    return data


if __name__ == "__main__":
    audit.cli(
        package.HERE,
        kit=package,
        verify_images=images,
        trajectory=package.trajectory,
        readers="A",
        writers="ASD",
        pairs=PAIRS,
        extra=gpu.control.score,
        reference_root=package.HERE.parent / "entry",
        preview="A",
        patched="SD",
        check_preview=evidence,
    )
