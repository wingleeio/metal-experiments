"""Verify the last GPU reader and the final output at every request."""

from pathlib import Path
from functools import partial
import sys, json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import report as gpu
from engine.consume import package
from engine.ring.report import evidence
from engine.views import report as audit
from engine.views.report import direct, host, quality, sha

ARMS = package.ARMS
PAIRS = ("FP", "FB", "FT", "PB", "PT", "BT")


def images(folder, m, tapes, reference):
    control = folder / "F.csv"
    baseline = direct.readcsv(control)
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215 and sum(q % 65536 == 0 for _, q in seq) == 801
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    assert checks["B"]["sha256"] == checks["T"]["sha256"]
    if reference:
        ref = json.loads((reference / "environment.json").read_text())
        assert ref["machine"] == m["machine"]
        for current, prior in (("F", "F"), ("B", "D"), ("T", "D")):
            assert dict(checks[current], arm=prior) == ref["checks"][prior]
            assert checks[current]["sha256"] == sha(reference / (prior + ".csv"))
    for arm in ARMS:
        spec = checks[arm]
        path = folder / (arm + ".csv")
        assert spec["arm"] == arm and spec["origins"] == 3072 and spec["passed"]
        assert spec["sha256"] == sha(path)
        assert spec["width"] == 1531 and spec["height"] == dict(F=3074, P=3073, B=1922, T=1922)[arm]
        assert spec["last"] == checks["F"]["last"]
        actual = host.summary(path.read_bytes(), control.read_bytes())
        assert all(spec[k] == v for k, v in actual.items())
        rows = direct.readcsv(path)
        q = quality(rows, baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == spec["changed"]
        if arm in "FP":
            assert 4 * 1531 * spec["height"] <= spec["storage"] <= 32 * 2**20
        if arm in "BT":
            assert spec["buffers"] == 2
            assert not q["max_error"] and not any(int(r["different"]) for r in rows)
            assert 0 < spec["runs"] <= spec["pixels"] <= 1531 * 3072
            count = spec["buffers"]
            for item in ("solids", "batches", "runs"):
                assert 0 < spec[item] == checks["B"][item]
            assert 4 * 1531 * 1922 * count <= spec["buffer_bytes"] == checks["B"]["buffer_bytes"]
            assert spec["index_bytes"] == (
                12 * 3073
                + 8 * spec["solids"]
                + 34 * spec["batches"]
                + 12 * spec["runs"]
                + 6 * 961 * count
            )
            assert spec["storage"] == spec["buffer_bytes"] + spec["index_bytes"] <= 32 * 2**20
        yield dict(arm=arm, origins=3072, storage=spec["storage"], **q)


if __name__ == "__main__":
    audit.cli(
        package.HERE,
        kit=package,
        verify_images=images,
        trajectory=package.trajectory,
        readers="",
        writers="B",
        pairs=PAIRS,
        extra=gpu.control.score,
        reference_root=package.HERE.parent / "ring",
        check_patches=partial(evidence, arms=ARMS, full="FP", dual="BT", consumer=True),
    )
