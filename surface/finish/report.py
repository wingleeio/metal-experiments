"""Rebuild endpoint comparisons from native code, saved opportunities and full Metal readbacks."""

from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import subprocess
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.finish import replay
from surface.stop.positions import images
from analyze import write_table, quantile

HERE, ROOT = replay.HERE, replay.ROOT
DATA = HERE / "data"
INPUTS = [
    "src/Glide.h",
    "surface/finish/experimental.h",
    "surface/finish/replay.c",
    "floor/pixels.m",
    "floor/stop_pixels.h",
    "src/scroll.dream",
    "src/Renderer.m",
    "src/Metal4.m",
    "src/scroll.metal",
    "src/Pack.c",
    "src/Pack.h",
]


def compile_native(dest):
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Isrc",
            "surface/finish/replay.c",
            "-lm",
            "-o",
            dest,
        ],
        check=True,
        cwd=ROOT,
    )


def changes(positions, projected):
    # The last nonzero displacement and the transition back to stationary
    # are observable even when VSync cadence itself is perfect.
    motion = [0.0]
    for (t0, a), (t1, b) in zip(positions, positions[1:]):
        if t1 - t0 > 1.5 / 120:
            motion.append(0.0)
        motion.append(replay.displacement(projected[b], projected[a]))
    last = next((abs(d) for d in reversed(motion) if d), 0.0)
    motion.append(0.0)
    return dict(last_step_px=last, peak_delta_px=max(abs(b - a) for a, b in zip(motion, motion[1:])))


def readbacks(examples, folder):
    by_key = {}
    for s, ids in replay.uniforms(examples).items():
        path = folder / (s + ".csv")
        recorded = [(r["path"], r["trial"], r["leg"], ts) for r, ts in examples if r["scene"] == s]
        w, h = (1440, 900) if s == "list" else (1531, 961)
        with path.open() as stream:
            raw = list(csv.DictReader(stream))
        assert [int(r["q16"]) for r in raw] == ids
        projected = {
            int(r["q16"]): int(r["q16"]) // replay.UNIT + int(r["numerator"]) / int(r["denominator"])
            for r in raw
        }
        assert all(0 <= int(r["max_error"]) <= 2 for r in raw)
        table = images(recorded, path, replay.ARMS, w, h)
        tracks = {(k, n, i): ts for k, n, i, ts in recorded}
        for row in table["image_tails.csv"]:
            key = (row["label"], row["trial"], row["leg"])
            assert key not in by_key
            row.update(changes(tracks[key], projected))
            by_key[key] = row
    rows = []
    for r, _ in examples:
        pixels = by_key.pop((r["path"], r["trial"], r["leg"]))
        for k, v in pixels.items():
            if k not in ("label", "trial", "leg"):
                r[k] = v
        rows.append(r)
    assert not by_key
    return rows


def summarize(rows):
    groups = list(dict.fromkeys(r["group"] for r in rows))
    for group in [*groups, "other", "all"]:
        for path in replay.ARMS:
            selected = [
                r
                for r in rows
                if r["path"] == path
                and (
                    group == "all" or r["group"] == group or group == "other" and r["group"] != "direct"
                )
            ]
            assert selected
            exact = [r["exact_ms"] for r in selected if r["exact_ms"] is not None]
            yield dict(
                group=group,
                path=path,
                stops=len(selected),
                resolved=len(exact),
                zero_first=sum(r["first_exact_zero"] for r in selected),
                attempts=sum(r["attempts"] or r["terminal"] for r in selected),
                unused=sum(r["unused"] for r in selected),
                exact_p50_ms=median(exact) if exact else None,
                exact_p95_ms=quantile(exact, 0.95),
                exact_max_ms=max(exact, default=None),
                half_p50_ms=median(r["half_ms"] for r in selected if r["half_ms"] is not None),
                peak_px=max(r["max_step_px"] for r in selected),
                over_one=sum(r["max_step_px"] > 1 + 1 / 65536 for r in selected),
                backwards=sum(r["backwards"] for r in selected),
                max_gap_ms=max(r["max_change_interval_ms"] for r in selected),
                median_variation=median(r["variation_per_px"] for r in selected),
                last_step_p50_px=median(r["last_step_px"] for r in selected),
                last_step_p95_px=quantile([r["last_step_px"] for r in selected], 0.95),
                peak_delta_p50_px=median(r["peak_delta_px"] for r in selected),
                peak_delta_p95_px=quantile([r["peak_delta_px"] for r in selected], 0.95),
            )


def paired(rows):
    previous = {(r["trial"], r["leg"]): r for r in rows if r["path"] == "extended"}
    for path in replay.ARMS[1:]:
        for group in ("direct", "other", "all"):
            selected = [
                r
                for r in rows
                if r["path"] == path
                and (group == "all" or (group == "direct") == (r["group"] == "direct"))
            ]
            for k in (
                "exact_ms",
                "half_ms",
                "max_step_px",
                "max_change_interval_ms",
                "variation_per_px",
                "last_step_px",
                "peak_delta_px",
                "attempts",
            ):
                diff = []
                for r in selected:
                    a = previous[r["trial"], r["leg"]][k]
                    b = r[k]
                    if a is not None and b is not None:
                        diff.append(b - a)
                yield dict(
                    group=group,
                    path=path,
                    metric=k,
                    matched=len(diff),
                    missing=len(selected) - len(diff),
                    lower=sum(d < -1.0e-7 for d in diff),
                    higher=sum(d > 1.0e-7 for d in diff),
                    median_change=median(diff),
                    maximum_change=max(diff),
                    minimum_change=min(diff),
                )


def evaluate(native, folder):
    audit, examples = replay.segments(native)
    rows = readbacks(examples, folder)
    records = {
        "trials.csv": audit,
        "stops.csv": rows,
        "summary.csv": list(summarize(rows)),
        "paired.csv": list(paired(rows)),
    }
    return records


def verify(folder=DATA, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with TemporaryDirectory() as temp:
        out = Path(temp)
        native = out / "replay"
        compile_native(native)
        records = evaluate(native, folder)
        for file, rows in records.items():
            dest = out / file
            write_table(dest, rows)
            if write:
                (folder / file).write_bytes(dest.read_bytes())
            else:
                assert dest.read_bytes() == (folder / file).read_bytes(), file
        files = {p: replay.sha(ROOT / p) for p in INPUTS}
        files.update({scene + ".csv": replay.sha(folder / (scene + ".csv")) for scene in replay.NAMES})
        manifest = folder / "sources.json"
        if write:
            manifest.write_text(json.dumps(files, indent=2, sort_keys=True) + "\n")
        else:
            assert files == json.loads(manifest.read_text())
        audit = records["trials.csv"]
        results = sum(t["total"] for t in audit)
        assert (
            len(audit) == 78
            and results == 87203
            and len(records["stops.csv"]) == 4 * len(audit) * len(replay.ARMS)
        )
        return dict(
            launches=len(audit), submissions=results, stops=4 * len(audit), arms=len(replay.ARMS)
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=DATA)
    p.add_argument("--write", action="store_true")
    p.add_argument("--offsets", action="store_true")
    a = p.parse_args()
    if a.offsets:
        with TemporaryDirectory() as d:
            c = Path(d) / "replay"
            compile_native(c)
            _, items = replay.segments(c)
            replay.save_offsets(items, a.folder)
    else:
        print(json.dumps(verify(a.folder, a.write), sort_keys=True))
