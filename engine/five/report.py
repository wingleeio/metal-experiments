"""Read back the five-step test with the original, taper and bounded policies."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys, csv, argparse, json

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.five.make import HERE, compile_policy
from engine.finish.report import ROOT, SOURCES, baseline, replay, table, strategies
from engine.finish.build import HERE as PRIOR

ARMS = ["extended", "taper", "bounded", "five"]


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def merge_gaps(tracks, folder):
    # Use the immediately preceding positive frame and the positive terminal
    # opportunities, including any additional copies after the endpoint.
    pages = {}
    for shape in replay.NAMES:
        pages[shape] = {
            int(r["q16"]): int(r["q16"]) // 65536 + int(r["numerator"]) / int(r["denominator"])
            for r in read(folder / (shape + ".csv"))
        }
    for entry, timeline in tracks:
        count = entry["terminal"] - entry["terminal_zero"]
        assert 1 <= count < len(timeline)
        images = timeline[-count - 1 :]
        y = [pages[entry["scene"]][q] for t, q in images]
        omitted = [abs(replay.displacement(b, a)) for a, b in zip(y, y[2:])]
        yield dict(
            trial=entry["trial"],
            leg=entry["leg"],
            path=entry["path"],
            last_us=entry["last_us"],
            span=entry["remainder_px"],
            lost=entry["terminal_zero"],
            omissions=len(omitted),
            worst_px=max(omitted, default=0.0),
            over=sum(x > 1.0 for x in omitted),
        )


def compare(folder, write, generate):
    with TemporaryDirectory() as d, strategies(ARMS):
        binary = compile_policy(Path(d) / "replay")
        launches, tracks = replay.segments(binary)
        table(baseline.DATA / "trials.csv", launches, False)
        assert len(tracks) == 1248
        if generate:
            replay.save_offsets(tracks, folder)
            return
        rows = baseline.readbacks(tracks, folder)
        # Re-read all three controls. Gaps and zero feedback must agree too.
        prev = read(PRIOR / "data/stops.csv")
        assert len(prev) == len(rows)
        for shape in replay.NAMES:
            name = shape + ".csv"
            old = {r["q16"]: r for r in read(PRIOR / "data" / name)}
            for r in read(folder / name):
                if r["q16"] in old:
                    assert old[r["q16"]] == r
        old = [r for r in prev if r["path"] != "half"]
        ctrl = [r for r in rows if r["path"] != "five"]
        with TemporaryDirectory() as t:
            p = Path(t) / "control.csv"
            table(p, ctrl, True)
            assert read(p) == old
        summary = list(baseline.summarize(rows))
        merged = list(merge_gaps(tracks, folder))
        comparisons = []
        for i in range(0, len(rows), 4):
            a, b = rows[i + 2 : i + 4]
            ca, cb = merged[i + 2 : i + 4]
            assert a["trial"] == b["trial"] and a["leg"] == b["leg"] and a["resolved"] and b["resolved"]
            assert ca["omissions"] == cb["omissions"]
            comparisons.append(
                dict(
                    trial=a["trial"],
                    leg=a["leg"],
                    scene=a["scene"],
                    group=a["group"],
                    bounded=a["exact_ms"],
                    five=b["exact_ms"],
                    ms=b["exact_ms"] - a["exact_ms"],
                    attempts=b["attempts"] - a["attempts"],
                    larger_final=int(b["last_step_px"] > a["last_step_px"] + 1.0e-9),
                    larger_change=int(b["peak_delta_px"] > a["peak_delta_px"] + 1.0e-9),
                    new_jump=int(b["max_step_px"] > 1.0 >= a["max_step_px"]),
                    reverse=b["backwards"],
                    longer=int(b["max_change_interval_ms"] > a["max_change_interval_ms"] + 1.0e-5),
                    merged_delta=cb["over"] - ca["over"],
                    merged_from=ca["worst_px"],
                    merged_to=cb["worst_px"],
                )
            )
        for name, allrows in (
            ("stops", rows),
            ("merge", merged),
            ("summary", summary),
            ("comparison", comparisons),
        ):
            table(folder / (name + ".csv"), allrows, write)
        fingerprints = {
            "sources": {
                p: replay.sha(ROOT / p)
                for p in [
                    *SOURCES,
                    "engine/finish/report.py",
                    *(
                        "engine/five/" + n
                        for n in ("make.py", "test.c", "DMFive.h", "PLAN.md", "report.py")
                    ),
                ]
            },
            "images": {k: replay.sha(folder / (k + ".csv")) for k in replay.NAMES},
        }
        path = folder / "checks.json"
        if write:
            path.write_text(json.dumps(fingerprints, indent=2, sort_keys=True) + "\n")
        assert fingerprints == json.loads(path.read_bytes())
        print(
            "Earlier",
            sum(x["ms"] < 0 for x in comparisons),
            "later",
            sum(x["ms"] > 0 for x in comparisons),
        )
        print(
            {
                k: sum(x[k] for x in comparisons)
                for k in (
                    "larger_final",
                    "larger_change",
                    "new_jump",
                    "reverse",
                    "longer",
                    "merged_delta",
                )
            }
        )
        for x in summary:
            if x["group"] in ("direct", "all") and x["path"] in ("bounded", "five"):
                print(x["group"], x["path"], x["attempts"], x["exact_p50_ms"], x["exact_max_ms"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", nargs="?", type=Path, default=HERE / "data")
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--offsets", action="store_true")
    options = cli.parse_args()
    compare(options.folder.resolve(), options.write, options.offsets)
