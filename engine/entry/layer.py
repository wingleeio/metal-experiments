"""Verify the cadence variant on CARenderer against the recorded bounded layer images."""

import argparse, csv, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.entry.build import HERE, ROOT, generate
from engine.finish import handoff as prior
from surface.arrival import clock, interrupt, images as oracle, report
from surface.arrival.admission import images as gpu
from surface.arrival.images import sha, checked_sources, save
from surface.arrival.phase.compare import table

HEADERS = (*prior.HEADERS, "DMEntry.h", "DMCadence.h")
FILES = (
    [x for x in prior.SOURCES if not x.startswith("build/")]
    + [
        "engine/entry/" + s
        for s in ("DMEntry.h", "DMCadence.h", "build.py", "application.sh", "layer.py")
    ]
    + [
        "build/admit/C/" + s
        for s in (*HEADERS, "Layer.h", "gpu.m", "bench.m", "scroll.metallib", "check-images")
    ]
)
OUTPUT = HERE / "layer"


def check(folder, collect):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    env = folder / "environment.json"
    before = json.loads((prior.DATA / "environment.json").read_bytes())
    if collect:
        folder.mkdir(parents=True)
        meta = dict(source={n: sha(ROOT / n) for n in FILES}, images={})
    else:
        meta = json.loads(env.read_bytes())
    checked_sources(meta["source"], FILES)
    for name in (
        "bench.m",
        "gpu.m",
        "Events.h",
        "Layer.h",
        "Arrival.h",
        "Relay.h",
        "DMFinish.h",
        "scroll.metallib",
    ):
        assert before["source"]["build/admit/B/" + name] == meta["source"]["build/admit/C/" + name]
    changes = []
    ends = []
    paused = []
    jumps = []

    def view(label, ops, scale, frames, a=0, b=1000000):
        oldkey = label + "-B"
        path = prior.DATA / (oldkey + ".images.csv")
        assert sha(path) == before["images"][oldkey]["sha256"]
        reference = oracle.run.driver.read(path)
        current = gpu.image(folder, label, "C", ops, scale, frames, meta, collect, a, b)
        metrics = meta["images"][label + "-C"]
        assert metrics["input"] == before["images"][oldkey]["input"]
        assert len(reference) == len(current) and metrics["peak_px"] < 0.004
        changed = same_bytes = 0
        for x, y in zip(reference, current):
            if x["q16"] == y["q16"]:
                assert x == y
            elif x["sha256"] == y["sha256"]:
                # A two-unit change on the Q16 grid can have exactly the same
                # BGRA8 output. Require one exact integer for this comparison.
                a0, b0 = int(x["q16"]), int(y["q16"])
                assert abs(a0 - b0) <= 2 and (a0 % 65536 == 0 or b0 % 65536 == 0), (label, a0, b0)
                same_bytes += 1
            else:
                changed += 1
        changes.append(
            dict(
                scenario=label,
                frames=len(current),
                changed=changed,
                same_bytes=same_bytes,
                error_px=metrics["peak_px"],
            )
        )
        return current

    with TemporaryDirectory() as d:
        binary = generate(Path(d) / "owner", "carry")
        for name in HEADERS:
            assert meta["source"]["build/admit/C/" + name] == sha(binary.parent / name)
        base = {}
        for label, scale, ops in oracle.schedules():
            seq = next(clock.evaluate([ops], binary))
            pics = view(label, ops, scale, seq)
            name = label.split("-")[0]
            if name == "interrupt":
                continue
            if label == name + "-0":
                base[name] = (seq, pics)
            ref, images = base[name]
            score, _ = report.summarize(label, "R", seq, pics, ref, images)
            paused.append(dict(score, arm="C"))
            ends.extend(dict(t, arm="C") for t in report.endpoints(label, seq, pics, ref, "R"))
        cancelled = interrupt.exercise(binary)
        for scale in (1, 2):
            view("cancel-" + str(scale), interrupt.script()[0], scale, cancelled)
        for label, ops, a, b, case in gpu.jumps():
            seq = next(clock.evaluate([ops], binary))
            pics = view(label, ops, 2, seq, a, b)
            jumps.append(
                dict(scenario=label, frames=len(pics), **gpu.inspect_jump(case, seq, pics, a, b))
            )

    with (prior.DATA / "endpoints.csv").open() as f:
        saved = list(csv.DictReader(f))
    assert (
        len(ends) == len(saved) == 48 and len(changes) == len(meta["images"]) == 37 and len(jumps) == 21
    )
    for r, old in zip(ends, saved):
        assert old["scenario"] == r["scenario"] and int(old["leg"]) == r["leg"]
        r["vs_previous"] = r["actual_tick"] - int(old["actual_tick"])
    for name, rows in (
        ("changes", changes),
        ("endpoints", ends),
        ("summary", paused),
        ("jumps", jumps),
    ):
        table(folder / (name + ".csv"), rows, collect)
    if collect:
        save(env, meta)
    print(
        sum(t["frames"] for t in changes),
        "images",
        sum(t["changed"] for t in changes),
        "changed",
        sum(t["vs_previous"] != 0 for t in ends),
        "different stops",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=OUTPUT)
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    check(a.folder.resolve(), a.collect)
