"""Cross the scene with the physical display at one fixed drawable size."""

import argparse
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from surface import bench, report
from analyze import write_table


def design(rounds=4):
    spec = bench.plan("contact", 0, True, 120, rounds)
    spec["base"] = (
        "--input replay --replay-motion lab/fixtures/continuous.csv --width 1531 --height 961 --hz 120"
    )
    flags = spec["cases"]["map"].replace("settle", "extend")
    spec["cases"] = {
        scene + str(i): flags + f" --screen {i}" + (" --cards" if scene == "cards" else "")
        for i in (0, 1)
        for scene in ("list", "cards")
    }
    spec["seed"] = 18493
    return spec


def contrasts(trials):
    out = []
    by_trial = {(r["iteration"], r["label"]): r for r in trials}
    for first, second in (
        ("list0", "list1"),
        ("cards0", "cards1"),
        ("list0", "cards0"),
        ("list1", "cards1"),
    ):
        pairs = [(r, by_trial[i, second]) for (i, label), r in by_trial.items() if label == first]
        for field in (
            "busy_pct",
            "clean",
            "short",
            "bad_steps",
            "first_move_ms",
            "direct_p95_ms",
            "turn_ms",
            "tail_gap_ms",
            "tail_variation",
            "cpu_pct",
            "gpu_us_each",
            "gpu_mw",
            "gpu_uj_each",
            "phys_mib",
        ):
            delta = [b[field] - a[field] for a, b in pairs]
            out.append(
                dict(
                    reference=first,
                    label=second,
                    metric=field,
                    pairs=len(pairs),
                    lower=sum(d < 0 for d in delta),
                    higher=sum(d > 0 for d in delta),
                    median_delta=median(delta),
                    min_delta=min(delta),
                    max_delta=max(delta),
                )
            )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--rounds", type=int, default=4)
    p.add_argument("--report", action="store_true")
    args = p.parse_args()
    if not args.report:
        bench.screen("contact", args.folder.resolve(), design(args.rounds))
    results = report.reconstruct(args.folder)
    results["contrasts.csv"] = contrasts(results["trials.csv"])
    for name, rows in results.items():
        write_table(args.folder / name, rows)
