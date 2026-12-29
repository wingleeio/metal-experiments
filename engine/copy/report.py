"""Check each complete destination and the exact command used to write it."""

from pathlib import Path
from statistics import median
import sys, json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as gpu
from engine.copy import package
from engine.entry import response
from lab.playout.report import project
from engine.views import report as audit
from engine.views.report import base, direct, host, quality, sha

ARMS = package.ARMS
PAIRS = ("FC", "FH", "FK", "CH", "HK")


def images(folder, m, tapes, reference):
    control = folder / "F.csv"
    baseline = direct.readcsv(control)
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215 and sum(q % 65536 == 0 for _, q in seq) == 801
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    assert checks["C"]["sha256"] == checks["H"]["sha256"]
    if reference:
        ref = json.loads((reference / "environment.json").read_text())
        assert ref["machine"] == m["machine"]
        assert checks["F"] == ref["checks"]["F"]
        assert checks["F"]["sha256"] == sha(reference / "F.csv")
    for arm in ARMS:
        spec = checks[arm]
        path = folder / (arm + ".csv")
        assert spec["arm"] == arm and spec["origins"] == 3072 and spec["passed"]
        assert spec["sha256"] == sha(path)
        if arm == "K":
            assert spec["width"] == spec["height"] == 0 and 0 < spec["storage"] < 4 * 1531 * 3072
        else:
            assert spec["width"] == 1531 and spec["height"] == dict(F=3074, C=3073, H=3073)[arm]
        assert spec["last"] == checks["F"]["last"]
        actual = host.summary(path.read_bytes(), control.read_bytes())
        assert all(spec[k] == v for k, v in actual.items())
        rows = direct.readcsv(path)
        q = quality(rows, baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == spec["changed"]
        if arm in "FCH":
            assert 4 * 1531 * spec["height"] <= spec["storage"] <= 32 * 2**20
        if arm == "H":
            assert spec["storage"] == checks["C"]["storage"]
        yield dict(arm=arm, origins=3072, storage=spec["storage"], **q)


def evidence(folder, m, tapes):
    dates = list(response.runs())
    points = {k: project(direct.readcsv(folder / (k + ".csv"))) for k in ARMS}
    first, sections, paths, transfers, starts = [], [], [], [], []
    for group, block, phase, k in m["schedule"]:
        key = dict(scenario=group, block=block, arm=k)
        meta, frames, events = base.read(folder / f"{group}-{block}-{k}.log.gz")
        misses = sum(audit.missed(r) for r in frames if r["request"])
        paths.append(
            response.one(folder, m, {"missed": misses}, points[k], key, dates, first, sections)
        )
        for r in frames:
            assert not any(
                r[h]
                for h in ("lane", "stores", "backing", "exposed", "crossed", "prepare1", "prepare2")
            )
            kind = 0
            if not r["code"]:
                assert r["end"] > r["start"] > 0 and r["inflight"] in (1, 2)
                if k in "CH":
                    kind = 1
                    if k == "H" and r["q16"] % 65536 == 0:
                        top = (2111 - (int(r["q16"]) >> 16)) % 3072
                        kind = 2 + int(top + 961 > 3072)
            assert r["transfer"] == kind
        # Count transitions in input order, including requests refused before encoding.
        whole = 0
        before = len(starts)
        for r in frames:
            if not r["request"]:
                continue
            if not r["q16"] % 65536:
                whole += 1
                continue
            if whole:

                def elapsed(a, b):
                    return round((r[b] - r[a]) * 1e6, 6) if not r["code"] else ""

                starts.append(
                    dict(
                        **key,
                        request=int(r["request"]),
                        tick=int(r["tick"]),
                        after_whole=whole,
                        missed=int(audit.missed(r)),
                        code=int(r["code"]),
                        entry_us=round((r["entry"] - r["due"]) * 1e6, 6),
                        cpu_us=elapsed("entry", "returned"),
                        gpu_us=elapsed("start", "end"),
                        completed_us=elapsed("due", "end"),
                    )
                )
            whole = 0
        assert len(starts) - before == 48
        for integer in (True, False):
            asks = [r for r in frames if r["request"] and (r["q16"] % 65536 == 0) == integer]
            assert len(asks) == (801 if integer else 414)
            writes = [r for r in asks if not r["code"]]
            gpu_time = [1e6 * (r["end"] - r["start"]) for r in writes]
            cpu_time = [1e6 * (r["returned"] - r["entry"]) for r in writes]
            one, two = (sum(r["transfer"] == v for r in writes) for v in (2, 3))
            assert one + two == (len(writes) if k == "H" and integer else 0)
            transfers.append(
                dict(
                    **key,
                    position="whole" if integer else "fraction",
                    requests=len(asks),
                    commands=len(writes),
                    one=one,
                    two=two,
                    missed=sum(audit.missed(r) for r in asks),
                    gpu_us=median(gpu_time),
                    gpu_p99_us=base.pct(gpu_time),
                    cpu_us=median(cpu_time),
                    cpu_p99_us=base.pct(cpu_time),
                )
            )
    return dict(transfers=transfers, starts=starts, first=first, sections=sections, paths=paths)


if __name__ == "__main__":
    audit.cli(
        package.HERE,
        kit=package,
        verify_images=images,
        trajectory=package.trajectory,
        readers="",
        writers="CHK",
        pairs=PAIRS,
        extra=gpu.control.score,
        reference_root=package.HERE.parent / "consume",
        check_patches=evidence,
        unpainted="K",
    )
