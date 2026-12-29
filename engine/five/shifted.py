"""Repeat the earlier four asynchronous tests with one additional holdout."""

import argparse, csv, sys
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.five.make import compile_policy, HERE
from engine.finish import build, shifted
from surface.arrival import interrupt
from surface.arrival.phase import compare


def check(folder, write):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if write:
        folder.mkdir(exist_ok=True, parents=True)
    rng = Random(4273985)
    phases = rng.sample(range(8333), 8)
    extra = ("fifth", rng.sample(range(-5000, 6001), 5), False, phases)
    with TemporaryDirectory() as d:
        root = Path(d)
        clients = {
            "R": build.build(root / "bounded", "bounded"),
            "five": compile_policy(root / "five", True),
        }
        for binary in clients.values():
            interrupt.exercise(binary)
        allrows = []
        summary = []
        for group, shifts, mid, offsets in (*shifted.plans(), extra):
            rows = compare.held(clients, shifts, mid, True, dict.fromkeys(clients, "R"), offsets)
            for r in rows:
                if r["arm"] == "R":
                    r["arm"] = "bounded"
                r["prior"] = "bounded"
            if group != "fifth":
                with (build.HERE / "shifted" / (group + ".csv")).open() as f:
                    saved = [r for r in csv.DictReader(f) if r["arm"] == "bounded"]
                actual = [r for r in rows if r["arm"] == "bounded"]
                assert len(saved) == len(actual) == 1280
                for a, b in zip(saved, actual):
                    for k in (
                        "leg",
                        "name",
                        "tick",
                        "delay_ms",
                        "phase_us",
                        "shift_us",
                        "max_hold",
                        "large",
                        "wide_large",
                        "reverse",
                    ):
                        assert a[k] == str(b[k])
            compare.table(folder / (group + ".csv"), rows, write)
            allrows.extend(rows)
            for method in ("bounded", "five"):
                summary.append(shifted.metrics(group, method, [r for r in rows if r["arm"] == method]))
            print(
                group,
                *(summary[-1][k] for k in ("earlier", "later", "longer_hold", "new_large")),
                flush=True,
            )
        for method in ("bounded", "five"):
            summary.append(shifted.metrics("all", method, [r for r in allrows if r["arm"] == method]))
        compare.table(folder / "summary.csv", summary, write)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?", default=HERE / "shifted")
    cli.add_argument("--write", action="store_true")
    arg = cli.parse_args()
    check(arg.folder.resolve(), arg.write)
