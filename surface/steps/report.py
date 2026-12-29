"""Count lost time in the momentum finish using only submitted, recorded opportunities."""

from __future__ import annotations
import argparse
import json
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import sys
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.finish import replay, report as timing
from analyze import write_table, quantile

HERE = Path(__file__).resolve().parent
POLICIES = ("extended", "taper", "step", "stepTaper")
FILES = [
    f for f in timing.INPUTS if f not in ("surface/finish/experimental.h", "surface/finish/replay.c")
] + [
    "surface/finish/report.py",
    "surface/finish/replay.py",
    "surface/stop/positions.py",
    "surface/steps/Step.h",
    "surface/steps/replay.c",
    "surface/steps/PLAN.md",
    "surface/steps/report.py",
]


@contextmanager
def evaluator():
    prior = replay.ARMS
    with TemporaryDirectory() as temp:
        binary = Path(temp) / "clock"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-O3",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Isrc",
                "surface/steps/replay.c",
                "-lm",
                "-o",
                binary,
            ],
            check=True,
            cwd=replay.ROOT,
        )
        try:
            replay.ARMS = POLICIES
            yield binary
        finally:
            replay.ARMS = prior


def groups(data):
    yield "all", data
    for label, test in (
        ("direct", lambda r: r["group"] == "direct"),
        ("display", lambda r: r["renderer"] != "demand"),
        ("worker", lambda r: r["renderer"] == "demand"),
        *(
            (g, lambda r, name=g: r["renderer"] == "demand" and r["group"] == name)
            for g in ("list", "cards", "irregular")
        ),
    ):
        subset = [r for r in data if test(r)]
        assert subset
        yield label, subset


def summarize(data):
    for name, members in groups(data):
        for policy in POLICIES:
            rows = [r for r in members if r["path"] == policy]
            stops = [r["exact_ms"] for r in rows if r["resolved"]]
            yield dict(
                group=name,
                path=policy,
                stops=len(rows),
                resolved=len(stops),
                zero_first=sum(r["first_exact_zero"] for r in rows),
                attempts=sum(r["attempts"] or r["terminal"] for r in rows),
                exact_p50_ms=median(stops),
                exact_p95_ms=quantile(stops, 0.95),
                exact_max_ms=max(stops),
                half_p50_ms=median(r["half_ms"] for r in rows if r["half_ms"] is not None),
                peak_px=max(r["max_step_px"] for r in rows),
                over_one=sum(r["max_step_px"] > 1 + 1 / 65536 for r in rows),
                backwards=sum(r["backwards"] for r in rows),
                max_gap_ms=max(r["max_change_interval_ms"] for r in rows),
                variation=median(r["variation_per_px"] for r in rows),
                last_step_p50_px=median(r["last_step_px"] for r in rows),
                last_step_p95_px=quantile([r["last_step_px"] for r in rows], 0.95),
                peak_delta_p50_px=median(r["peak_delta_px"] for r in rows),
            )


def comparisons(data):
    for group, members in groups(data):
        for a, b in [("extended", "step"), ("taper", "stepTaper"), ("extended", "stepTaper")]:
            refs = {(r["trial"], r["leg"]): r for r in members if r["path"] == a}
            paired = [(refs[r["trial"], r["leg"]], r) for r in members if r["path"] == b]
            assert len(paired) == len(refs) == len(members) // len(POLICIES)
            for k in (
                "exact_ms",
                "half_ms",
                "attempts",
                "consumed",
                "first_exact_zero",
                "equal",
                "max_step_px",
                "max_change_interval_ms",
                "last_step_px",
                "peak_delta_px",
                "variation_per_px",
                "backwards",
            ):
                d = [y[k] - x[k] for x, y in paired if x[k] is not None and y[k] is not None]
                yield dict(
                    group=group,
                    reference=a,
                    target=b,
                    metric=k,
                    matched=len(d),
                    missing=len(paired) - len(d),
                    lower=sum(v < -1e-7 for v in d),
                    higher=sum(v > 1e-7 for v in d),
                    median=median(d),
                    minimum=min(d),
                    maximum=max(d),
                )


def verify(folder, offsets=False, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with evaluator() as binary:
        audit, examples = replay.segments(binary)
        assert len(audit) == 78 and sum(r["total"] for r in audit) == 87203 and len(examples) == 312 * 4
        if offsets:
            replay.save_offsets(examples, folder)
            return
        data = timing.readbacks(examples, folder)
        assert sum(r["renderer"] == "demand" for r in data) == 4 * 48
        tables = {
            "trials.csv": audit,
            "stops.csv": data,
            "summary.csv": list(summarize(data)),
            "changes.csv": list(comparisons(data)),
        }
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for name, rows in tables.items():
                file = root / name
                write_table(file, rows)
                if write:
                    (folder / name).write_bytes(file.read_bytes())
                else:
                    assert file.read_bytes() == (folder / name).read_bytes(), name
        manifest = {f: replay.sha(replay.ROOT / f) for f in FILES}
        for page, ids in replay.uniforms(examples).items():
            assert (folder / f"{page}.txt").read_text() == "".join(f"{q}\n" for q in ids)
            manifest[page] = replay.sha(folder / f"{page}.csv")
        file = folder / "sources.json"
        if write:
            file.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        else:
            assert json.loads(file.read_text()) == manifest
        print("87,203 original positions matched. Compared 264 display-driven and 48 worker endings.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "data")
    opts = p.add_mutually_exclusive_group()
    opts.add_argument("--write", action="store_true")
    opts.add_argument("--offsets", action="store_true")
    args = p.parse_args()
    verify(args.folder, args.offsets, args.write)
