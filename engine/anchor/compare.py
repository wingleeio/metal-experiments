"""Check each interruption twice with identical blocked callback dates."""

import argparse, random, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.anchor import build, lanes
from engine.entry import build as entry
from surface.arrival import clock, interrupt
from surface.arrival.phase import compare

HERE = Path(__file__).resolve().parent
SEED = 0xA49C3


def scenarios():
    yield 0, None
    r = random.Random(SEED)
    phases = r.sample(range(1, 8334), 8)
    shifts = r.sample(range(-5200, 5700), 5)
    for phase in phases:
        for shift in shifts:
            yield phase, shift


def visual_stop(rows, spec, phase):
    # First permanent exact position, whether or not the zero-delta marker
    # has also arrived. An accepted endpoint is scored separately.
    lo, hi, _, q, *_ = spec
    first = rows[0]["tick"]

    def index(us):
        return ((us - phase) * clock.HZ + clock.TICK - 1) // clock.TICK - first

    last = next(r["tick"] for r in reversed(rows[index(lo) : index(hi)]) if r["R"]["q"] != q)
    return last + 1


def compare_trace(name, phase, shift, binaries):
    plans = list(lanes.plans(name, phase, shift))
    seqs = {k: list(clock.evaluate([ops for _, _, ops in plans], bin)) for k, bin in binaries.items()}
    narrow = list(compare.leg_data(name))
    wide = list(compare.leg_data(name, 400000))
    for i, (model, gap, ops) in enumerate(plans):
        base = dict(
            fixture=name,
            phase_us=phase,
            shift_us="preset" if shift is None else shift,
            model=model,
            gap_ms=gap,
        )
        ref = seqs["C"][i]
        work = dict(base, blocked=sum(s["blocked"] for s in ref))
        for k, r in seqs.items():
            assert [v["blocked"] for v in r[i]] == [v["blocked"] for v in ref]
            for field in ("early", "callbacks", "mutations", "installs"):
                work[k + "_" + field] = r[i][-1]["R"][field]
        work["edited"] = sum(v["R"]["q"] != w["R"]["q"] for v, w in zip(ref, seqs["K"][i]))
        yield True, work
        for leg, (spec, long) in enumerate(zip(narrow, wide), 1):
            raw = [r[i] for r in seqs.values()]

            def extract(v, s):
                return compare.leg(v, s, phase)

            (a, prev), (b, after) = [extract(v, spec) for v in raw]
            (aa, aprev), (bb, bafter) = [extract(v, long) for v in raw]
            c0, k0 = [extract(v[0], spec)[0]["tick"] for v in seqs.values()]
            cv, kv = [visual_stop(v, spec, phase) for v in raw]
            assert cv <= a["tick"] and kv <= b["tick"]

            def new_count(old, new, pred):
                return sum(pred(y) and not pred(old.get(t, 0.0)) for t, y in new.items())

            def large(y):
                return abs(y) > 1.0

            def reverse(y):
                return y < 0.0

            yield (
                False,
                dict(
                    base,
                    leg=leg,
                    expected=c0,
                    k_expected=k0,
                    stop_c=a["tick"],
                    stop_k=b["tick"],
                    delta=b["tick"] - a["tick"],
                    c_extra=a["tick"] - c0,
                    k_extra=b["tick"] - k0,
                    visible_c=cv,
                    visible_k=kv,
                    visible_delta=kv - cv,
                    hold_c=a["max_hold"],
                    hold_k=b["max_hold"],
                    wide_hold_c=aa["max_hold"],
                    wide_hold_k=bb["max_hold"],
                    new_large=new_count(prev, after, large),
                    wide_new_large=new_count(aprev, bafter, large),
                    new_reverse=new_count(prev, after, reverse),
                    wide_new_reverse=new_count(aprev, bafter, reverse),
                    peak_c=a["peak_px"],
                    peak_k=b["peak_px"],
                    last_c=a["last_px"],
                    last_k=b["last_px"],
                    change_c=a["max_change_px"],
                    change_k=b["max_change_px"],
                ),
            )


def summarize(group, model, items, work):
    def count(pred):
        return sum(pred(r) for r in items)

    def extra(field):
        return sum(r["K_" + field] - r["C_" + field] for r in work)

    return dict(
        group=group,
        model=model,
        legs=len(items),
        c_late=count(lambda x: x["c_extra"] > 0),
        k_late=count(lambda x: x["k_extra"] > 0),
        earlier=count(lambda x: x["delta"] < 0),
        later=count(lambda x: x["delta"] > 0),
        visibly_earlier=count(lambda x: x["visible_delta"] < 0),
        visibly_later=count(lambda x: x["visible_delta"] > 0),
        added_hold=count(lambda x: x["hold_k"] > x["hold_c"]),
        wide_hold=count(lambda x: x["wide_hold_k"] > x["wide_hold_c"]),
        larger_peak=count(lambda x: x["peak_k"] > x["peak_c"]),
        larger_last=count(lambda x: x["last_k"] > x["last_c"]),
        larger_change=count(lambda x: x["change_k"] > x["change_c"]),
        **{
            z: sum(x[z] for x in items)
            for z in ("new_large", "wide_new_large", "new_reverse", "wide_new_reverse")
        },
        extra_early=extra("early"),
        extra_callbacks=extra("callbacks"),
        extra_installs=extra("installs"),
        changed=sum(r["edited"] for r in work),
    )


def run(write):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rows, work = [], []
    with TemporaryDirectory() as d:
        bins = {
            "C": entry.generate(Path(d) / "current", "carry"),
            "K": build.generate(Path(d) / "anchor"),
        }
        for binary in bins.values():
            interrupt.exercise(binary)
        for phase, shift in scenarios():
            for name in ("continuous", "mixed"):
                for is_work, row in compare_trace(name, phase, shift, bins):
                    if (
                        row["model"] == "control"
                        and shift is not None
                        and any(
                            w["fixture"] == name
                            and w["phase_us"] == phase
                            and w["model"] == "control"
                            and w["shift_us"] != shift
                            for w in work
                        )
                    ):
                        continue
                    (work if is_work else rows).append(row)
    summary = []
    for g in ("preset", "shifted"):
        for model in ("control", "split", "linked", "before"):

            def subset(data):
                return [
                    x
                    for x in data
                    if x["model"] == model and (x["shift_us"] == "preset") == (g == "preset")
                ]

            use = subset(rows)
            if use:
                summary.append(summarize(g, model, use, subset(work)))
    assert len(rows) == len(work) * 4 == 80 + 64 + 2560
    for k, data in (("endings", rows), ("work", work), ("comparison", summary)):
        compare.table(HERE / (k + ".csv"), data, write)
    for r in summary:
        print(r)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    run(parser.parse_args().write)
