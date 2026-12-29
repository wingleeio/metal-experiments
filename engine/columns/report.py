"""Reproduce the column geometry and pixel tests and reprice every measured request."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.columns import package
from engine.columns.package import ARMS, HERE, sha
from engine.views import report
from surface.arrival.direct import host, report as direct
from surface.bands.run import quality

PAIRS = ("FP", "FL", "FB", "PL", "PB", "LB")
SHAPES = dict(F=(1531, 3074), P=(462, 1729), L=(462, 3073), B=(462, 3073))


def images(folder, m, tapes, reference):
    baseline = folder / "F.csv"
    data = direct.readcsv(baseline)
    stream = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    for k in ARMS:
        path = folder / f"{k}.csv"
        a = checks[k]
        assert a["arm"] == k and a["sha256"] == sha(path)
        assert (a["width"], a["height"]) == SHAPES[k]
        assert a["storage"] >= a["width"] * a["height"] * 4
        assert a["origins"] == 3072 and a["passed"] and a["last"] == checks["F"]["last"]
        assert 1 <= a["instances"] <= a["width"] and (k == "B" or a["instances"] == 1)
        if reference:
            assert sha(path) == sha(reference / ("P.csv" if k == "P" else "F.csv"))
        info = host.summary(path.read_bytes(), baseline.read_bytes())
        assert all(a[name] == v for name, v in info.items())
        q = quality(direct.readcsv(path), data, stream, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        assert q["hash_differences"] == a["changed"]
        if k in "LB":
            assert sha(path) == sha(baseline)
        yield dict(arm=k, origins=a["origins"], storage=a["storage"], instances=a["instances"], **q)


if __name__ == "__main__":
    report.cli(HERE, kit=package, headers=(HERE / "header.patch",), verify_images=images, pairs=PAIRS)
