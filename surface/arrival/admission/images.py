"""Audit the final owner on new Metal output, including the real pixels of each jump."""

from __future__ import annotations
import argparse, csv, json, os, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock, images as oracle, interrupt, report
from surface.arrival.admission import source
from surface.arrival.admission.source import HERE, ROOT, BUILD
from surface.arrival.phase import prepare, cover, compare
from surface.arrival.images import sha, digest, checked_sources, save
from surface.bands.run import quality, displacement

FILES = source.FILES + ["surface/arrival/admission/images.py"]


def jumps():
    for gate in ("first", "second", "third"):
        p = prepare.HERE / "boundary" / (gate + ".csv")
        with p.open() as f:
            for r in csv.DictReader(f):
                if r["arm"] != "R" or not int(r["large"]):
                    continue
                n, phase, gap, offset, i = (
                    r["name"],
                    int(r["phase_us"]),
                    int(r["delay_ms"]),
                    int(r["shift_us"]),
                    int(r["leg"]),
                )
                start, _, last, *_ = list(compare.leg_data(n, 400000))[i - 1]
                a = (start - phase) * 120 // 1000000 - 1
                b = (last + 155000 - phase) * 120 // 1000000
                label = f"{gate}-{n}-{phase}-{offset}-{gap}-{i}"
                yield label, compare.shifted(n, phase, gap, offset), a, b, r


def image(folder, label, arm, ops, scale, rows, meta, collect, first=0, last=1000000, baseline=None):
    payload = oracle.encode(ops)
    key = f"{label}-{arm}"
    p = folder / (key + ".images.csv")
    if collect:
        program = BUILD / arm / "check-images"
        command = [program, "R", str(scale), str(first), str(last)]
        data = subprocess.check_output(
            command, input=payload, cwd=ROOT, timeout=360, env={**os.environ, "MTL_DEBUG_LAYER": "1"}
        )
        p.write_bytes(data)
    pics = oracle.run.driver.read(p)
    points = [(r["tick"] / 120.0, r["R"]["q"]) for r in rows if first <= r["tick"] <= last]
    q = quality(pics, pics if baseline is None else baseline, points, 1531, 961)
    assert not q["hash_differences"] and q["max_error"] <= 1
    info = dict(**q, input=digest(payload), sha256=sha(p), scale=scale, first_tick=first, last_tick=last)
    if collect:
        meta["images"][key] = info
        save(folder / "environment.json", meta)
        print(key, len(pics), q["peak_px"], flush=True)
    else:
        assert meta["images"][key] == info
    return pics


def inspect_jump(original, rows, pics, a, b):
    name, phase, i = original["name"], int(original["phase_us"]), int(original["leg"])
    seq = [s for s in rows if a <= s["tick"] <= b]
    assert len(seq) == len(pics) == b - a + 1
    spec = list(compare.leg_data(name))[i - 1]
    dest = spec[3]
    target, _ = compare.leg(rows, spec, phase)
    score = {}
    for interval in (250000, 400000):
        lo = list(compare.leg_data(name, interval))[i - 1][0]
        steps = []
        for j in range(1, len(seq)):
            tick = seq[j]["tick"]
            if tick * 1000000 < (lo - phase) * 120 or tick > target["tick"]:
                continue
            step = displacement(report.projection(pics[j]), report.projection(pics[j - 1])) * spec[5]
            assert step >= -0.004 and int(pics[j]["q16"]) == seq[j]["R"]["q"]
            if seq[j]["R"]["q"] != seq[j - 1]["R"]["q"]:
                assert pics[j]["sha256"] != pics[j - 1]["sha256"] and step > 0
            steps.append((abs(step), tick))
        peak, tick = max(steps)
        assert dest == int(pics[target["tick"] - a]["q16"])
        score.update(
            {
                f"peak_{interval // 1000}_px": peak,
                f"at_{interval // 1000}": tick,
                f"over_{interval // 1000}": sum(v > 1.0 for v, t in steps),
            }
        )
    return dict(stop=target["tick"], **score)


def check(folder, collect=False):
    if not __debug__:
        raise RuntimeError("Use assertions")
    env = folder / "environment.json"
    if collect:
        folder.mkdir(exist_ok=False, parents=True)
        meta = dict(source={k: sha(ROOT / k) for k in FILES}, images={})
    else:
        meta = json.loads(env.read_bytes())
    checked_sources(meta["source"], FILES)
    baseline = json.loads((clock.HERE / "data/environment.json").read_bytes())
    with TemporaryDirectory() as d:
        bins = {k: cover.compile_owner(Path(d) / k, k) for k in "RG"}
        for k, path in bins.items():
            for n in ("Relay.h", "Arrival.h", "Events.h", "Glide.h"):
                assert sha(path.parent / n) == meta["source"][f"build/admit/{k}/{n}"]
            for n in ("bench.m", "Layer.h", "scroll.metallib"):
                prior = "build/balance/" if n != "scroll.metallib" else "build/arrival/"
                assert meta["source"][f"build/admit/{k}/{n}"] == baseline["source"][prior + n]
        ref = {}
        scores = []
        steps = []
        stops = []
        for label, scale, ops in oracle.schedules():
            rows = next(clock.evaluate([ops], bins["G"]))
            intr = label.startswith("interrupt")
            key = label if intr else label.split("-")[0] + "-0"
            if key == label:
                path = clock.HERE / "data" / (key + "-J.images.csv")
                assert sha(path) == baseline["images"][key + "-J"]["sha256"]
                ref[key] = (rows, oracle.run.driver.read(path))
            normal, original = ref[key]
            pics = image(
                folder,
                label,
                "G",
                ops,
                scale,
                rows,
                meta,
                collect,
                baseline=original if key == label else None,
            )
            s, m = report.summarize(label, "R", rows, pics, normal, original)
            scores.append(dict(s, arm="G"))
            steps.extend(dict(x, arm="G") for x in m)
            if not intr:
                stops.extend(dict(x, arm="G") for x in report.endpoints(label, rows, pics, normal, "R"))
        rows = interrupt.exercise(bins["G"])
        for scale in (1, 2):
            p = clock.HERE / "interrupt" / f"{scale}-J.images.csv"
            assert (
                sha(p)
                == json.loads((p.parent / "environment.json").read_bytes())["images"][f"{scale}-J"][
                    "sha256"
                ]
            )
            image(
                folder,
                f"cancel-{scale}",
                "G",
                interrupt.script()[0],
                scale,
                rows,
                meta,
                collect,
                baseline=oracle.run.driver.read(p),
            )
        tail = []
        for label, ops, a, b, r in jumps():
            for arm, binary in bins.items():
                rows = next(clock.evaluate([ops], binary))
                pics = image(folder, label, arm, ops, 2, rows, meta, collect, a, b)
                tail.append(
                    dict(test=label, arm=arm, frames=len(pics), **inspect_jump(r, rows, pics, a, b))
                )
    assert len(tail) == 42 and len(meta["images"]) == 16 + len(tail)
    for k, v in (("summary", scores), ("endpoints", stops), ("steps", steps), ("jumps", tail)):
        compare.table(folder / (k + ".csv"), v, collect)
    ends = [s for s in stops if s["scenario"].split("-")[1] in ("5", "10", "20", "50")]
    print("checked", sum(t["count"] for t in meta["images"].values()), "images")
    print(
        "on time",
        sum(r["added"] <= 0 for r in ends),
        "of",
        len(ends),
        "max",
        max(r["exact_ms"] for r in ends),
    )
    for k in "RG":
        group = [r for r in tail if r["arm"] == k]
        print(
            k,
            "peak near stop",
            max(r["peak_250_px"] for r in group),
            "over one in 250 / 400 ms",
            sum(r["over_250"] for r in group),
            sum(r["over_400"] for r in group),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=HERE / "images")
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    check(a.folder, a.collect)
