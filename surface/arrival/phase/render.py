"""Render both experimental owners and verify every image against the native trajectory."""

from __future__ import annotations
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock, images, interrupt, report
from surface.arrival.images import sha, digest, save, checked_sources
from surface.arrival.phase import compare, prepare
from surface.arrival.phase.prepare import HERE, ROOT

ARMS = "PD"
SOURCES = [k for k in images.FILES if not k.startswith("build/arrival/")]
SOURCES.extend(["surface/arrival/interrupt.py", "surface/arrival/report.py", "tests/arrival.c"])
SOURCES.extend(
    "surface/arrival/phase/" + name
    for name in (
        "PLAN.md",
        "LAG.md",
        "prepare.py",
        "build.sh",
        "check.c",
        "relay.patch",
        "clock.patch",
        "glide.patch",
        "render.py",
    )
)
ARTIFACTS = (
    "Arrival.h",
    "Events.h",
    "Relay.h",
    "Glide.h",
    "Layer.h",
    "client.m",
    "bench.m",
    "client",
    "scroll.metallib",
)
SOURCES.extend("build/phase/" + arm + "/" + n for arm in ARMS for n in ARTIFACTS)


def jobs():
    yield from images.schedules()
    for scale in (1, 2):
        yield f"cancel-{scale}", scale, interrupt.script()[0]


def verify(folder, collect):
    if not __debug__:
        raise RuntimeError("Use assertions")
    env = folder / "environment.json"
    if collect:
        folder.mkdir(exist_ok=False, parents=True)
        meta = dict(source={name: sha(ROOT / name) for name in SOURCES}, images={})
    else:
        meta = json.loads(env.read_text())
    checked_sources(meta["source"], SOURCES)
    tasks = list(jobs())
    totals = []
    stops = []
    movement = []
    existing = json.loads((clock.HERE / "data/environment.json").read_bytes())
    cancels = json.loads((clock.HERE / "interrupt/environment.json").read_bytes())
    with TemporaryDirectory() as d:
        for arm in ARMS:
            owner = Path(d) / arm
            binary = prepare.native(owner, arm)
            hashes = {n: meta["source"][f"build/phase/{arm}/{n}"] for n in ARTIFACTS}
            for n in ("Arrival.h", "Events.h", "Relay.h", "Glide.h", "client.m"):
                assert sha(owner / n) == hashes[n], n
            for n in ("bench.m", "Layer.h", "scroll.metallib"):
                previous = "build/balance/" if n != "scroll.metallib" else "build/arrival/"
                assert hashes[n] == existing["source"][previous + n], n
            uninterrupted = {}
            for (name, scale, ops), rows in zip(
                tasks, clock.evaluate([v for _, _, v in tasks], binary)
            ):
                label = f"{name}-{arm}"
                payload = images.encode(ops)
                cancelled = name.startswith("cancel-")
                contact = cancelled or name.startswith("interrupt")
                base = name if contact else name.split("-")[0] + "-0"
                if cancelled:
                    prior = clock.HERE / "interrupt" / f"{scale}-J.images.csv"
                    fingerprint = cancels["images"][f"{scale}-J"]["sha256"]
                else:
                    prior = clock.HERE / "data" / f"{base}-J.images.csv"
                    fingerprint = existing["images"][f"{base}-J"]["sha256"]
                assert sha(prior) == fingerprint
                normal = images.run.driver.read(prior)
                if name == base:
                    uninterrupted[name] = rows
                    assert all(
                        int(p["q16"]) == s["J"]["q"] == s["R"]["q"] for s, p in zip(rows, normal)
                    )
                with patch.object(images, "OUT", ROOT / "build/phase" / arm):
                    pics, signature = images.run_one(folder / label, "R", scale, payload, collect)
                poses = [(r["tick"] / 120.0, r["R"]["q"]) for r in rows]
                quality = images.run.bands.quality(
                    pics, normal if name == base else pics, poses, 1531, 961
                )
                assert quality["max_error"] <= 1 and not quality["hash_differences"], (label, quality)
                entry = dict(
                    **quality,
                    sha256=signature,
                    reference=fingerprint,
                    input=digest(payload),
                    scale=scale,
                )
                if collect:
                    meta["images"][label] = entry
                    save(env, meta)
                    print(label, len(pics), quality["peak_px"], flush=True)
                else:
                    assert meta["images"][label] == entry
                ref = uninterrupted[base]
                summary, marks = report.summarize(name, "R", rows, pics, ref, normal)
                totals.append(dict(summary, arm=arm))
                movement.extend(dict(m, arm=arm) for m in marks)
                if not contact:
                    ends = report.endpoints(name, rows, pics, ref, "R")
                    stops.extend(dict(m, arm=arm) for m in ends)
    assert len(meta["images"]) == len(tasks) * len(ARMS)
    for k, rows in (("summary", totals), ("steps", movement), ("endpoints", stops)):
        compare.table(folder / f"{k}.csv", rows, collect)
    print(sum(r["count"] for r in meta["images"].values()), "checked images")
    for arm in ARMS:

        def selected(group):
            return [
                r
                for r in group
                if r["arm"] == arm and r["scenario"].split("-")[1] in ("5", "10", "20", "50")
            ]

        ends = selected(stops)
        known = [r for r in selected(movement) if r["latest"]]
        assert len(ends) == 32 and len(known) == 374
        print(
            arm,
            len(ends),
            sum(r["added"] <= 0 for r in ends),
            "on schedule",
            max(r["exact_ms"] for r in ends),
            "ms longest",
            sum(r["moving"] for r in known),
            "moving",
            sum(r["matches"] for r in known),
            "matched",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "images")
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    verify(a.folder, a.collect)
