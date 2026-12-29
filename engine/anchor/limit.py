"""Test four shorter variants, then just the selected variant on unseen phase grids."""

from pathlib import Path
import argparse, random, subprocess, sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.anchor import compare as cases

TRIALS = {
    "defer": """
    if (out->anchored && !packet.ended) {
        TailState *f = &out->after.tail;
        if (!f->count) return false;
        PendingDelta *d = &f->deltas[f->count-1];
        if (d->when != f->progress) return false;
        d->when += 1./RelayHz;
        f->y = glideWrap(out->curve.y[0],3072.);
        if (!relayBuild(&out->curve,&out->after,3072.)) return false;
    }
""",
    "one": """
    if (out->anchored && ((replacement ? &c->before : s)->tail.count > 1 || packet.ended))
        return false;
""",
    "below_cap": """
    if (out->anchored && !packet.ended && out->after.tail.count &&
        out->after.tail.deltas[out->after.tail.count-1].duration >= .2)
        return false;
""",
    "horizon": """
    // The first key is already on screen at the first date. Count intervals.
    if (out->anchored && out->curve.count > 1+RelayHz/10) return false;
""",
}
SEEDS = (620167, 962477, 804703)


def schedules(seed):
    if seed == cases.SEED:
        yield from cases.scenarios()
    else:
        rng = random.Random(seed)
        phases = rng.sample(range(1, 8334), 8)
        shifts = rng.sample(range(-5200, 5700), 5)
        for phase in phases:
            for shift in shifts:
                yield phase, shift


def checks(bins, seed, examples):
    rows = []
    work = []
    done = set()
    for phase, shift in schedules(seed):
        for fixture in ("continuous", "mixed"):
            for counts, row in cases.compare_trace(fixture, phase, shift, bins):
                if row["model"] == "control" and (fixture, phase) in done:
                    continue
                (work if counts else rows).append(row)
            done.add((fixture, phase))
    for group in ("preset", "development") if seed == cases.SEED else ("independent",):
        for model in ("control", "split", "linked", "before"):

            def subset(data):
                return [
                    x
                    for x in data
                    if x["model"] == model and (x["shift_us"] == "preset") == (group == "preset")
                ]

            legs = subset(rows)
            if not legs:
                continue
            assert len(legs) == 4 * len(subset(work))
            if group != "preset":
                assert len(legs) == (64 if model == "control" else 1280)
            if group == "independent":
                for r in legs:
                    if (
                        r["delta"]
                        or r["last_k"] > r["last_c"]
                        or r["change_k"] > r["change_c"]
                        or r["peak_k"] > r["peak_c"]
                        or r["visible_delta"]
                        or r["hold_k"] > r["hold_c"]
                        or r["wide_hold_k"] > r["wide_hold_c"]
                        or r["new_large"]
                        or r["new_reverse"]
                        or r["wide_new_large"]
                        or r["wide_new_reverse"]
                    ):
                        examples.append(dict(seed=seed, **r))
            yield dict(seed=seed, **cases.summarize(group, model, legs, subset(work)))


def configure(k, original, piece):
    p = k.parent / "Arrival.h"
    marker = "    out->tick = tick;"
    p.write_text(cases.build.replace(original, marker, piece + marker))
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            f"-I{k.parent}",
            k.parent / "replay.c",
            "-lm",
            "-o",
            k,
        ],
        check=True,
    )


def limited(folder):
    k = cases.build.generate(folder)
    configure(k, (k.parent / "Arrival.h").read_text(), TRIALS["horizon"])
    return k


def run(write):
    if not __debug__:
        raise RuntimeError("Use assertions")
    scores = []
    examples = []
    with TemporaryDirectory() as tmp:
        c = cases.entry.generate(Path(tmp) / "entry", "carry")
        k = cases.build.generate(Path(tmp) / "anchor")
        p = k.parent / "Arrival.h"
        original = p.read_text()
        for variant, piece in TRIALS.items():
            configure(k, original, piece)
            cases.interrupt.exercise(k)
            for seed in (cases.SEED, *SEEDS) if variant == "horizon" else (cases.SEED,):
                for row in checks({"C": c, "K": k}, seed, examples):
                    scores.append(dict(variant=variant, **row))
                    print(
                        variant,
                        seed,
                        row["model"],
                        "earlier",
                        row["earlier"],
                        "later",
                        row["later"],
                        "holds",
                        row["added_hold"],
                        flush=True,
                    )
    cases.compare.table(cases.HERE / "limits.csv", scores, write)
    cases.compare.table(cases.HERE / "limits-changed.csv", examples, write)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    run(cli.parse_args().write)
