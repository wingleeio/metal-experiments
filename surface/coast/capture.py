"""Build immutable plans from one ended input at a time and audit the old samples."""

from __future__ import annotations
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.finish import replay, report
from surface.finish.replay import recover, UNIT, ROOT, packets, windows, FIX, displacement
from analyze import write_table

HERE = Path(__file__).resolve().parent
SCENES = {"cards": (1531, 961, 1), "list": (1440, 900, 0), "wide": (1531, 961, 0)}
FILES = [
    "surface/coast/" + s
    for s in ("PLAN.md", "Coast.h", "Layer.h", "capture.py", "plan.c", "build.sh", "pixels.m")
] + [
    "src/Glide.h",
    "src/Surface.h",
    "src/scroll.dream",
    "src/Renderer.m",
    "src/scroll.metal",
    "src/Pack.c",
    "surface/finish/replay.py",
    "surface/finish/replay.c",
    "surface/finish/experimental.h",
]


def plans():
    items = []
    with TemporaryDirectory() as folder:
        native = Path(folder) / "check"
        c = Path(folder) / "plans"
        report.compile_native(native)
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-O3",
                "-Isrc",
                "-Werror",
                "-Wall",
                "-Wextra",
                "surface/coast/plan.c",
                "-lm",
                "-o",
                c,
            ],
            check=True,
            cwd=ROOT,
        )
        for group, name, scene, meta, frames, counts in replay.apply(native):
            assert not counts["changed"] and not counts["pending"]
            epoch = meta["epoch"]
            now = "sampled" if "demand" in meta["args"] else "target"
            static = "--doc-hz" not in meta["args"]
            lines = []
            for r in frames:
                event = epoch + round((r["input"] - epoch) * 1e6) * 1.0e-6
                frame = round(r[now] * 24000000) / 24000000
                y = recover(r["source_offset"]) / UNIT
                lines.append(f"{event:.17g} {frame:.17g} {y:.17g} {int(r['event_flags'])}\n")
            results = subprocess.check_output([c], input="".join(lines), text=True).splitlines()
            assert len(results) == len(frames)
            for r, line in zip(frames, results):
                q, p, start, *knots = line.split()
                assert (int(q), int(p)) == r["variants"]["taper"]
                r["begin_coast"] = int(start)
                r["knots"] = tuple(map(float, knots))
            fixture = FIX / ("mixed.csv" if group == "irregular" else "continuous.csv")
            for leg, (a, b, last, dest) in enumerate(windows(packets(fixture)), 1):
                end = [
                    r
                    for r in frames
                    if r["measured"]
                    and a <= (r["sampled"] - epoch) * 1.0e6 < b
                    and int(r["event_flags"]) & 5 == 5
                ]
                assert end and end[0]["begin_coast"] and all(not r["begin_coast"] for r in end[1:])
                first = end[0]
                curve = first["knots"]
                exact = next(
                    i
                    for i, r in enumerate(end, 1)
                    if r["actual"] > 0 and r["variants"]["taper"] == (recover(dest), 0)
                )
                if curve:
                    assert abs(displacement(curve[-1], dest)) < 1.0e-8
                    total = curve[-1] - curve[0]
                    assert 2 <= len(curve) <= 8 and 0 < abs(total) <= 3.5
                    assert all(total * (y - x) >= -1.0e-10 for x, y in zip(curve, curve[1:]))
                eligible = bool(static and curve and len({r["generation"] for r in end}) == 1)
                # Keep every example in the outcome table, including dynamic
                # pages, and never count a retry after the first positive end.
                items.append(
                    (
                        dict(
                            trial=name,
                            scene=scene,
                            leg=leg,
                            static=int(static),
                            eligible=int(eligible),
                            knots=len(curve),
                            first_zero=int(first["actual"] == 0),
                            zero=sum(r["actual"] == 0 for r in end[:exact]),
                            attempts=exact,
                            extra_submissions=(exact - 1 if eligible else 0),
                        ),
                        curve,
                    )
                )
    assert len(items) == 312
    return items


def cases(items):
    maps = {s: {} for s in SCENES}
    logs = []
    for r, curve in items:
        group = maps[r["scene"]]
        key = tuple(round(t, 10) for t in curve)
        identity = group.setdefault(key, len(group) + 1) if r["eligible"] else 0
        logs.append(dict(**r, case=identity))
    # Include synthetic geometry boundaries separately from recorded endings.
    # These are layer correctness checks, never fictitious trackpad results.
    for group in maps.values():
        for t in (
            (3071.125, 3071.375, 3071.875, 3072.375, 3073.0),
            (1.25, 0.875, 0.375, -0.375, -1.0),
            (0.25, 0.5, 0.75, 1.0, 1.125, 1.5, 2.0),
            (3071.0, 3071.5, 3072.0),
            (1.0, 0.5, 0.0),
        ):
            group[t] = len(group) + 1
    return logs, maps


def tape(group):
    return "".join(f"{k} {len(t)} " + " ".join(map(str, t)) + "\n" for t, k in group.items()).encode(
        "ascii"
    )


def store(folder, records, maps):
    folder.mkdir(parents=True, exist_ok=False)
    write_table(folder / "plans.csv", records)
    for scene, group in maps.items():
        (folder / (scene + ".txt")).write_bytes(tape(group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    records, maps = cases(plans())
    store(args.folder, records, maps)
    print(
        {"eligible": sum(r["eligible"] for r in records), "plans": {s: len(k) for s, k in maps.items()}}
    )
