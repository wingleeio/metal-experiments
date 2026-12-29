"""Rebuild guarded motion and check the complete compute and render comparison."""

from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.candidate import package
from engine.candidate.package import ARMS, HERE
from engine.views import report
from surface.arrival.direct import host, report as direct
from surface.tile.search import sha
from surface.bands.run import quality

PAIRS = ("FQ", "TQ", "VQ", "FT", "FV")
PRIMARY = ("cpu_ms", "gpu_ms", "end_mib", "gpu_mw")


def trajectory(base, original):
    d = base.parent / "candidate"
    points, tapes = package.regenerate(d, original)
    blobs = package.payload(d, tapes)
    # The base manifest covers the original G files. The extension pins the
    # new two headers and the exact amended tapes. Check what clang included.
    for filename in ("Glide.h", "Relay.h"):
        (base / filename).write_bytes(blobs["candidate/" + filename])
    return points, tapes, blobs


def images(folder, m, tapes, reference):
    f = folder / "F.csv"
    baseline = direct.readcsv(f)
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    for k in ARMS:
        a = checks[k]
        p = folder / f"{k}.csv"
        assert a["arm"] == k and a["origins"] == 3072 and a["passed"]
        h = "F" if k in "FT" else "V"
        assert a["sha256"] == sha(p) == checks[h]["sha256"]
        assert a["last"] == checks["F"]["last"] and a["storage"] == checks[h]["storage"]
        assert a["width"] == 1531 and a["height"] == (3074 if h == "F" else 4032)
        assert 4 * 1531 * a["height"] <= a["storage"] <= 32 * 2**20
        info = host.summary(p.read_bytes(), f.read_bytes())
        assert all(a[n] == v for n, v in info.items())
        rows = direct.readcsv(p)
        q = quality(rows, baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == a["changed"]
        if reference is not None:
            # The original G trajectory had different terminal positions.
            # Every unchanged request must reproduce the previous image.
            other = direct.readcsv(reference / f"{h}.csv")
            assert len(other) == len(rows)
            for r, b in zip(rows, other):
                if r["q16"] == b["q16"]:
                    assert r == b
        yield dict(arm=k, origins=3072, storage=a["storage"], **q)


def score(trials, pairs, summary):
    paired = []
    tallies = []
    ordinary = [r for r in trials if r["scenario"] == "normal"]
    for result in pairs:
        a, b = result["reference"], result["arm"]
        measured, changes = [], []
        for n in range(1, 9):
            x, y = ([r for r in ordinary if r["arm"] == k and r["block"] == n][0] for k in (a, b))
            diff = {
                k: 100 * (y[k] / x[k] - 1)
                for k in (
                    *PRIMARY,
                    "peak_mib",
                    "process_mj",
                    "gpu_mj",
                    "cpu_with_setup_ms",
                    "gpu_with_paint_ms",
                    "measured_gpu_mj",
                )
            }
            changes.append(diff)
            measured.append(y["measured_gpu_mj"] < x["measured_gpu_mj"])
            paired.append(
                dict(
                    reference=a,
                    arm=b,
                    block=n,
                    **diff,
                    both_missed=x["missed"] + y["missed"],
                    change_missed=y["missed"] - x["missed"],
                    together=int(all(diff[h] < 0 for h in PRIMARY)),
                )
            )
        first, second = (
            [r for r in summary if r["scenario"] == "normal" and r["arm"] == k][0] for k in (a, b)
        )
        med = {k: median(d[k] for d in changes) for k in changes[0]}
        all_costs = all(med[k] < 0 for k in PRIMARY)
        cost = all_costs and bool(result["passed"])
        timing = bool(second["timing"])
        tallies.append(
            dict(
                reference=a,
                arm=b,
                **med,
                raw_intervals_lower=sum(measured),
                meter_delta_mw=second["actual_pooled_mw"] - first["actual_pooled_mw"],
                four=result["four"],
                plus_misses=result["plus_misses"],
                power=result["passed"],
                cost=int(cost),
                timing=int(timing),
                both=int(cost and timing),
            )
        )
        print(f"{a} to {b}   cost {int(cost)}  timing {int(timing)}  same runs {result['four']}/8")
    return dict(change=paired, decision=tallies)


if __name__ == "__main__":
    # For stored data use the original F/V readbacks as the control.
    report.cli(
        HERE,
        kit=package,
        verify_images=images,
        trajectory=trajectory,
        readers="VQ",
        writers="TQ",
        pairs=PAIRS,
        extra=score,
        reference_root=HERE.parent / "views",
    )
