"""Verify the shorter owner in the local Metal compositor, including delayed endings."""

import argparse
import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.finish import build
from surface.arrival import clock, interrupt, images as oracle, report
from surface.arrival.admission import images as guarded
from surface.arrival.images import sha, save, checked_sources
from surface.arrival.phase import compare

HERE = build.HERE
ROOT = build.ROOT
PREVIOUS = guarded.HERE / "images"
DATA = HERE / "handoff"
HEADERS = ("Glide.h", "Relay.h", "Arrival.h", "Events.h", "DMFinish.h")
SOURCES = (
    [x for x in guarded.FILES if not x.startswith("build/")]
    + ["engine/finish/" + n for n in ("DMFinish.h", "build.py", "handoff.py", "handoff.sh")]
    + ["surface/relay/application.sh", "surface/relay/demo.m"]
    + [
        "build/admit/B/" + n
        for n in (*HEADERS, "Layer.h", "gpu.m", "bench.m", "scroll.metallib", "check-images")
    ]
)


def check(folder, collect):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    env = folder / "environment.json"
    old = json.loads((PREVIOUS / "environment.json").read_bytes())
    if collect:
        folder.mkdir(exist_ok=False, parents=True)
        meta = dict(source={k: sha(ROOT / k) for k in SOURCES}, images={})
    else:
        meta = json.loads(env.read_bytes())
    checked_sources(meta["source"], SOURCES)
    for n in ("gpu.m", "bench.m", "scroll.metallib", "Layer.h", "Events.h", "Arrival.h"):
        assert meta["source"]["build/admit/B/" + n] == old["source"]["build/admit/G/" + n]

    changes, summaries, steps, ends, jumps = [], [], [], [], []

    def sample(label, ops, scale, seq, first=0, last=1000000):
        pics = guarded.image(folder, label, "B", ops, scale, seq, meta, collect, first, last)
        key = label + "-G"
        before = PREVIOUS / (key + ".images.csv")
        assert old["images"][key]["sha256"] == sha(before)
        assert meta["images"][label + "-B"]["input"] == old["images"][key]["input"]
        prior = oracle.run.driver.read(before)
        assert len(pics) == len(prior)
        # Compare every shared position, including images during cancellation.
        diff = 0
        for a, b in zip(pics, prior):
            if a["q16"] == b["q16"]:
                assert a == b
            else:
                assert a["sha256"] != b["sha256"]
                diff += 1
        changes.append(
            dict(
                scenario=label,
                frames=len(pics),
                changed=diff,
                error_px=meta["images"][label + "-B"]["peak_px"],
            )
        )
        return pics

    with TemporaryDirectory() as d:
        binary = build.build(Path(d) / "bounded", "bounded")
        for name in HEADERS:
            assert sha(binary.parent / name) == meta["source"]["build/admit/B/" + name]
        baseline = {}
        for label, scale, ops in oracle.schedules():
            seq = next(clock.evaluate([ops], binary))
            pics = sample(label, ops, scale, seq)
            intr = label.startswith("interrupt")
            key = label if intr else label.split("-")[0] + "-0"
            if key == label:
                assert all(r["R"]["q"] == r["J"]["q"] for r in seq)
                baseline[key] = (seq, pics)
            ref, images = baseline[key]
            score, moving = report.summarize(label, "R", seq, pics, ref, images)
            summaries.append(dict(score, arm="B"))
            steps.extend(dict(r, arm="B") for r in moving)
            if not intr:
                ends.extend(dict(r, arm="B") for r in report.endpoints(label, seq, pics, ref, "R"))
        seq = interrupt.exercise(binary)
        for scale in (1, 2):
            sample("cancel-" + str(scale), interrupt.script()[0], scale, seq)
        for label, ops, a, b, case in guarded.jumps():
            seq = next(clock.evaluate([ops], binary))
            pics = sample(label, ops, 2, seq, a, b)
            jumps.append(
                dict(
                    test=label, arm="B", frames=len(pics), **guarded.inspect_jump(case, seq, pics, a, b)
                )
            )

    assert len(ends) == 48 and len(jumps) == 21 and len(changes) == len(meta["images"]) == 37
    with (PREVIOUS / "endpoints.csv").open() as f:
        prior = list(csv.DictReader(f))
    assert len(prior) == len(ends)
    for old, r in zip(prior, ends):
        assert old["scenario"] == r["scenario"] and int(old["leg"]) == r["leg"]
        r["vs_guard_ticks"] = r["actual_tick"] - int(old["actual_tick"])
    for prefix, rr in (
        ("summary", summaries),
        ("steps", steps),
        ("endpoints", ends),
        ("jumps", jumps),
        ("changes", changes),
    ):
        compare.table(folder / (prefix + ".csv"), rr, collect)
    if collect:
        save(env, meta)
    delays = [r for r in ends if r["scenario"].split("-")[1] in ("5", "10", "20", "50")]
    print(
        sum(r["frames"] for r in changes), "images,", sum(r["changed"] for r in changes), "changed vs G"
    )
    print(
        sum(r["added"] <= 0 for r in delays),
        "of",
        len(delays),
        "on time, worst",
        max(r["exact_ms"] for r in delays),
    )
    print(
        "Earlier",
        sum(r["vs_guard_ticks"] < 0 for r in ends),
        "later",
        sum(r["vs_guard_ticks"] > 0 for r in ends),
    )
    print("Peak of the 21 cases", max(r["peak_250_px"] for r in jumps))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?", default=DATA)
    cli.add_argument("--collect", action="store_true")
    opt = cli.parse_args()
    check(opt.folder.resolve(), opt.collect)
