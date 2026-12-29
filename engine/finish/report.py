"""Reprice the original stop opportunities. Only the original presents were measured."""

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager
import argparse, csv, json, sys, subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.finish import build
from engine.finish.build import HERE, ROOT
from surface.finish import replay, report as baseline
from surface.arrival.phase.compare import table

NAMES = ["extended", "taper", "bounded", "half"]
SOURCES = [
    *baseline.INPUTS,
    "engine/finish/DMFinish.h",
    "engine/finish/check.c",
    "engine/finish/PLAN.md",
    "engine/finish/build.py",
    "engine/finish/replay.c",
    "surface/finish/replay.py",
    "surface/finish/report.py",
    "surface/stop/positions.py",
]


@contextmanager
def strategies(names):
    saved = replay.ARMS
    try:
        replay.ARMS = names
        yield
    finally:
        replay.ARMS = saved


def compare(folder, write=False, generate=False):
    with TemporaryDirectory() as d, strategies(NAMES):
        binary = build.build(Path(d) / "trial", "replay")
        trials, tails = replay.segments(binary)
        assert len(trials) == 78 and len(tails) == 4 * 312
        table(baseline.DATA / "trials.csv", trials, False)
        if generate:
            replay.save_offsets(tails, folder)
            return
        results = baseline.readbacks(tails, folder)
        cases = list(baseline.summarize(results))
        for reference in ("extended", "taper"):
            selected = [reference, "bounded", "half"]
            with strategies(selected):
                subset = [r for r in results if r["path"] in selected]
                # The historical reducer looks up the reference by the
                # literal key "extended". Keep the actual reference in every output row.
                records = [dict(r, path="extended") if r["path"] == reference else r for r in subset]
                pairs = [dict(reference=reference, **r) for r in baseline.paired(records)]
            table(folder / (reference + ".csv"), pairs, write)
        # Check the rebuilt controls against every archived frame shared
        # with this experiment, including the projected position, not just q.
        for shape in replay.NAMES:
            name = shape + ".csv"
            with (baseline.DATA / name).open() as f:
                previous = {r["q16"]: r for r in csv.DictReader(f)}
            with (folder / name).open() as f:
                for row in csv.DictReader(f):
                    if row["q16"] in previous:
                        assert row == previous[row["q16"]]
        table(folder / "summary.csv", cases, write)
        table(folder / "stops.csv", results, write)
        meta = {
            "inputs": {k: replay.sha(ROOT / k) for k in SOURCES},
            "images": {k: replay.sha(folder / (k + ".csv")) for k in replay.NAMES},
        }
        path = folder / "checks.json"
        if write:
            path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        assert json.loads(path.read_bytes()) == meta
        for row in cases:
            if row["group"] in ("direct", "all"):
                print(
                    row["group"],
                    row["path"],
                    *(
                        round(row[k], 4)
                        for k in (
                            "attempts",
                            "exact_p50_ms",
                            "exact_p95_ms",
                            "exact_max_ms",
                            "peak_px",
                            "over_one",
                            "backwards",
                            "last_step_p50_px",
                            "peak_delta_p50_px",
                        )
                    ),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=HERE / "data")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--offsets", action="store_true")
    mode.add_argument("--write", action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("Use assertions")
    compare(a.folder.resolve(), a.write, a.offsets)
