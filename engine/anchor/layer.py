"""Check a late handoff and its counterexamples on a private CARenderer target."""

import argparse, csv, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.anchor import build, lanes
from engine.entry import layer as current
from surface.arrival import clock, report
from surface.arrival.admission import images as gpu
from surface.arrival.images import sha, checked_sources, save
from surface.arrival.phase import compare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUT = HERE / "layer"
FILES = [
    *current.FILES,
    *[
        "engine/anchor/" + f
        for f in ("build.py", "application.sh", "layer.py", "lanes.py", "DMAnchor.h", "endings.csv")
    ],
    *[
        "build/admit/K/" + f
        for f in (
            *current.HEADERS,
            "Layer.h",
            "DMAnchor.h",
            "gpu.m",
            "bench.m",
            "scroll.metallib",
            "check-images",
        )
    ],
]


def shifted():
    with (HERE / "endings.csv").open() as f:
        data = list(csv.DictReader(f))
    for mode in ("split", "linked"):
        cases = [r for r in data if r["model"] == mode and r["shift_us"] != "preset"]
        for field in ("hold", "change", "delta"):

            def loss(r):
                return (
                    -int(r["delta"])
                    if field == "delta"
                    else float(r[field + "_k"]) - float(r[field + "_c"])
                )

            row = max(cases, key=loss)
            if loss(row) <= 0:
                continue
            name = row["fixture"]
            phase, shift, delay, index = map(
                int, (row["phase_us"], row["shift_us"], row["gap_ms"], row["leg"])
            )
            ops = next(v for m, d, v in lanes.plans(name, phase, shift) if m == mode and d == delay)
            start, _, last, *_ = list(compare.leg_data(name, 400000))[index - 1]
            a = (start - phase) * 120 // 1000000 - 1
            b = (last - phase + 180000) * 120 // 1000000
            yield name + "-" + mode + "-" + field, ops, row, a, b


def check(folder, collect):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    env = folder / "environment.json"
    before = json.loads((current.OUTPUT / "environment.json").read_bytes())
    if collect:
        folder.mkdir(parents=True, exist_ok=True)
        meta = dict(source={n: sha(ROOT / n) for n in FILES}, images={})
    else:
        meta = json.loads(env.read_bytes())
    checked_sources(meta["source"], FILES)
    for path, h in before["source"].items():
        assert h == meta["source"][path]
        if path.startswith("build/admit/C/") and Path(path).name not in ("Arrival.h", "check-images"):
            assert h == meta["source"][path.replace("/C/", "/K/")]
    changes = []
    ends = []
    warnings = []

    def view(label, ops, first=0, last=1000000, reuse=False):
        pics = {}
        for key, binary in bins.items():
            source, m, take = (
                (current.OUTPUT, before, False) if reuse and key == "C" else (folder, meta, collect)
            )
            seq = next(clock.evaluate([ops], binary))
            pic = gpu.image(source, label, key, ops, 2, seq, m, take, first, last)
            metrics = m["images"][label + "-" + key]
            assert metrics["peak_px"] < 0.004
            pics[key] = (seq, pic, metrics)
        _, a, am = pics["C"]
        _, b, bm = pics["K"]
        assert am["input"] == bm["input"] and len(a) == len(b)
        different = changed = 0
        for x, y in zip(a, b):
            if x["q16"] == y["q16"]:
                assert x == y
            else:
                different += 1
                changed += x["sha256"] != y["sha256"]
        changes.append(
            dict(
                scenario=label,
                images=len(a),
                edited=different,
                changed=changed,
                current_err=am["peak_px"],
                anchored_err=bm["peak_px"],
            )
        )
        return pics

    with TemporaryDirectory() as d:
        bins = {
            "C": current.generate(Path(d) / "entry", "carry"),
            "K": build.generate(Path(d) / "anchor"),
        }
        for arm, binary in bins.items():
            for f in list(current.HEADERS) + (["DMAnchor.h"] if arm == "K" else []):
                assert meta["source"]["build/admit/" + arm + "/" + f] == sha(binary.parent / f)
        for name in ("continuous", "mixed"):
            for model, delay, ops in lanes.plans(name):
                label = (
                    name
                    + "-"
                    + (
                        "before"
                        if model == "before"
                        else ("split-" if model == "split" else "") + str(delay)
                    )
                )
                pics = view(label, ops, reuse=model != "split")
                if model == "control":
                    normal = pics
                for k, (seq, pixels, _) in pics.items():
                    base = [dict(r, J=r["R"]) for r in normal[k][0]]
                    for z in report.endpoints(label, seq, pixels, base, "R"):
                        leg = z["leg"]
                        spec = list(compare.leg_data(name))[leg - 1]
                        assert z["actual_tick"] == compare.leg(seq, spec, 0)[0]["tick"]
                        ends.append(dict(z, arm=k, model=model, delay=delay))
        for label, ops, case, a, b in shifted():
            for k, (seq, pixels, _) in view(label, ops, a, b).items():
                phase, idx = map(int, (case["phase_us"], case["leg"]))
                spec = list(compare.leg_data(case["fixture"]))[idx - 1]
                metrics, steps = compare.leg(seq, spec, phase)
                tick = metrics["tick"]
                assert (
                    tick == int(case["stop_" + k.lower()]) and int(pixels[tick - a]["q16"]) == spec[3]
                )
                assert not int(pixels[tick - a]["max_error"])
                ticks = [t for t in steps if pixels[t - a]["sha256"] != pixels[t - a - 1]["sha256"]]
                hold = max((v - u - 1 for u, v in zip(ticks, ticks[1:])), default=0)
                assert hold == int(case["hold_" + k.lower()])
                motion = [
                    spec[5] * (report.projection(pixels[t - a]) - report.projection(pixels[t - a - 1]))
                    for t in steps
                ] + [0.0]
                warnings.append(
                    dict(
                        scenario=label,
                        fixture=case["fixture"],
                        phase_us=phase,
                        shift_us=case["shift_us"],
                        gap_ms=case["gap_ms"],
                        leg=idx,
                        arm=k,
                        tick=tick,
                        hold=hold,
                        change=max(abs(u - v) for u, v in zip(motion, motion[1:])),
                    )
                )
    assert len(ends) == 160 and len(meta["images"]) == len(changes) * 2 - 12
    for key, rows in (("changes", changes), ("endpoints", ends), ("examples", warnings)):
        compare.table(folder / (key + ".csv"), rows, collect)
    print(
        sum(r["count"] for r in meta["images"].values()),
        "new images",
        sum(r["images"] for r in changes),
        "paired positions",
    )
    for key in ("C", "K"):
        for model in ("control", "linked", "split", "before"):
            v = [s for s in ends if s["arm"] == key and s["model"] == model]
            print(key, model, sum(x["added"] > 0 for x in v), "late of", len(v))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=OUTPUT)
    p.add_argument("--collect", action="store_true")
    args = p.parse_args()
    check(args.folder.resolve(), args.collect)
