"""Compare the reusable component with the original two textured draws."""

from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from surface.arrival.direct import host, report as direct
from engine import package
from engine.package import HERE, sha
from surface.arrival.admission import schedule, report as base
from surface.arrival.phase import compare, cover
from surface.bands.run import quality

ARMS = "FXAP"
PAIRS = ("FA", "XP", "FP", "AP")
REP = dict(F="F", A="F", X="X", P="X")


def ordering():
    rename = dict(zip("NFDX", "FXAP"))
    for mode, i, p, k in host.ordering():
        yield mode, i, p, rename[k]


def verify_images(folder, m, tapes, ref):
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    main = (folder / "F.csv").read_bytes()
    timing = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    for k in ARMS:
        p = folder / f"{k}.csv"
        card = checks[k]
        origin = REP[k]
        assert sha(p) == card["sha256"] == checks[origin]["sha256"]
        if ref:
            assert sha(p) == sha(ref / f"{origin}.csv")
        second = host.summary(p.read_bytes(), main)
        assert all(card[name] == v for name, v in second.items())
        assert card["arm"] == k and card["origins"] == 3072 and card["passed"]
        assert card["last"] == checks["F"]["last"]
        assert card["storage"] == checks[origin]["storage"] > 0
        assert (card["width"], card["height"]) == ((462, 1729) if origin == "X" else (1531, 3074))
        q = quality(direct.readcsv(p), direct.readcsv(folder / f"{origin}.csv"), timing, 1531, 961)
        assert not q["hash_differences"] and q["max_error"] <= 1
        yield dict(
            arm=k,
            reference=origin,
            storage=card["storage"],
            frames=q["count"],
            origins=card["origins"],
            identical=q["count"] - q["hash_differences"],
            peak_px=q["peak_px"],
        )


def check(folder, write=False, reference=None):
    m = json.loads((folder / "environment.json").read_bytes())
    with TemporaryDirectory() as d:
        b = Path(d) / "owner"
        points, tapes = schedule.tape(cover.compile_owner(b, "G"))
        direct.sources(m, folder, b, tapes, package, "component")
    assert len(bytes.fromhex(m["inputs"]["build/component/check"])) == 32
    data = {"pixels": list(verify_images(folder, m, tapes, reference))}
    if m["mode"] != "audit":
        trials = list(direct.trials(folder, m, points, tapes, ordering, ""))
        data.update(
            trials=trials,
            summary=list(base.totals(trials, ARMS)),
            differences=list(base.differences(trials, PAIRS, direct.EXTRA)),
        )
        if m["mode"] == "time":
            data["paired"] = list(direct.pairs(trials, PAIRS))
        for r in data["summary"]:
            print(
                m["machine"],
                r["scenario"],
                r["arm"],
                r["missed"],
                "missed",
                *(f"{k} {r[k]:.2f}" for k in ("cpu_ms", "gpu_ms", "end_mib", "gpu_mw")),
            )
    for key, rows in data.items():
        compare.table(folder / (key + ".csv"), rows, write)
    print("Checked", m["machine"], m["mode"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--reference", type=Path)
    a = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Use assertions")
    if a.folder:
        check(a.folder.resolve(), a.write, a.reference)
    else:
        assert not a.write and not a.reference
        for chip in ("m4", "m5"):
            check(HERE / chip, False, HERE.parent / "surface/arrival/direct" / chip)
