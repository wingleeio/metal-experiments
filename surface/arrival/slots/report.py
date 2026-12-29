"""Audit matched Metal 3 and Metal 4 draws, including the independent diagnostic run."""

from __future__ import annotations
import argparse, json, sys, statistics as st
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.direct import host, report as direct
from surface.arrival.slots import package, ledger
from surface.arrival.slots.package import HERE, sha
from surface.arrival.admission import schedule, report as base
from surface.arrival.phase import compare, cover
from surface.bands.run import quality

ARMS = "DXMZ"
PAIRS = ("DM", "XZ", "DX", "MZ")
REP = dict(D="D", M="D", X="X", Z="X")
MIB = 2**20


def ordering():
    rename = dict(zip("NFDX", "DXMZ"))
    for mode, i, p, k in host.ordering():
        yield mode, i, p, rename[k]


def verify_images(folder, m, tapes, ref):
    checks = m["checks"]
    assert set(checks) == set(ARMS)
    main = (folder / "D.csv").read_bytes()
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
        assert card["last"] == checks["D"]["last"]
        assert card["storage"] == checks[origin]["storage"] > 0
        assert (card["width"], card["height"]) == ((0, 0) if origin == "D" else (462, 1729))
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


def records(folder, package_hash, code):
    m = json.loads((folder / "environment.json").read_bytes())
    assert m["inputs"]["KIT.sha256"] == package_hash and m["inputs"]["build/slots/ledger"] == code
    manifest = dict((s[66:], s[:64]) for s in (folder / "KIT.sha256").read_text().splitlines())
    assert m["inputs"]["normal.tape"] == manifest["normal.tape"]
    assert len(m["cases"]) == len(list(ledger.plan()))
    for k, mode, i in ledger.plan():
        key = f"{k}-{mode}-{i}"
        file = folder / f"{key}.csv"
        assert sha(file) == m["cases"][key]
        data = direct.readcsv(file)
        stream = ["replay"] * 9 if mode == "paced" else ["batch"] * 7
        labels = ["start", "prepared", "before"] + ["warm"] * 5 + stream + ["quiet", "released", "idle"]
        assert [r["stage"] for r in data] == labels
        counts = (
            [16 + 150 * j for j in range(1, 9)] + [1231]
            if mode == "paced"
            else [2**j for j in range(5, 12)]
        )
        assert [int(r["frames"]) for r in data] == [0, 0, 0, 1, 2, 4, 8, 16] + counts + [counts[-1]] * 3
        prev = -1.0
        for n, r in enumerate(data):
            secs = float(r["seconds"])
            assert r["arm"] == k and secs >= prev
            prev = secs
            assert int(r["footprint"]) > 0 and int(r["resident"]) > 0 and int(r["peak"]) > 0
            if n > 0:
                assert int(r["source"]) > 0
            yield dict(
                arm=k,
                mode=mode,
                trial=i,
                stage=r["stage"],
                frames=int(r["frames"]),
                seconds=secs,
                **{
                    field + "_mib": int(r[field]) / MIB
                    for field in (
                        "footprint",
                        "graphics",
                        "resident",
                        "anonymous",
                        "compressed",
                        "peak",
                        "allocated",
                        "command_heaps",
                        "source",
                    )
                },
            )
        assert prev >= (15 if mode == "paced" else 0.99)


def memory(rows):
    scores = {}
    for r in rows:
        key = tuple(r[k] for k in ("arm", "mode", "stage", "frames"))
        scores.setdefault(key, []).append(r)
    for (arm, mode, stage, n), group in scores.items():
        assert len(group) == (1 if mode == "paced" else 3)
        yield dict(
            arm=arm,
            mode=mode,
            stage=stage,
            frames=n,
            trials=len(group),
            **{k: st.median(x[k] for x in group) for k in group[0] if k.endswith("_mib")},
        )


def check(folder, write=False, probe=None, reference=None):
    m = json.loads((folder / "environment.json").read_bytes())
    with TemporaryDirectory() as d:
        b = Path(d) / "owner"
        points, tapes = schedule.tape(cover.compile_owner(b, "G"))
        direct.sources(m, folder, b, tapes, package, "slots")
    data = {"pixels": list(verify_images(folder, m, tapes, reference))}
    if m["mode"] != "audit":
        trials = list(direct.trials(folder, m, points, tapes, ordering, "DM"))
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
    if probe:
        assert sha(probe / "KIT.sha256") == sha(folder / "KIT.sha256")
        env = json.loads((probe / "environment.json").read_bytes())
        assert (env["machine"], env["os"]) == (m["machine"], m["os"])
        observed = list(records(probe, m["inputs"]["KIT.sha256"], m["inputs"]["build/slots/ledger"]))
        compare.table(probe / "summary.csv", list(memory(observed)), write)
        print("Checked", len(observed), "diagnostic memory readings.")
    print("Checked", m["machine"], m["mode"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--reference", type=Path)
    a = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Use assertions")
    if a.folder:
        check(a.folder.resolve(), a.write, a.ledger, a.reference)
    else:
        assert not a.write and not a.ledger and not a.reference
        for chip in ("m4", "m5"):
            check(HERE / chip, False, HERE / ("memory-" + chip), HERE.parent / "direct" / chip)
