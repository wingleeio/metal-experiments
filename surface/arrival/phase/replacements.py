"""If the last replacement misses its date, inspect the curve that was already installed."""

from __future__ import annotations
import argparse, csv, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock
from surface.arrival.phase import compare, cover
from surface.arrival.phase.prepare import HERE
from surface.bands.run import displacement


def replacements(folder):
    with (folder / "edges.csv").open() as f:
        for a in csv.DictReader(f):
            if a["cutoff"] != "1000" or float(a["lead_us"]) >= 999.999:
                continue
            ops = compare.shifted(a["name"], *[int(a[k]) for k in ("phase", "gap", "shift")])
            i = next(i for i, k in enumerate(ops) if k[0] and k[2] == int(a["packet"]))
            tick = int(a["tick"])
            assert ops[i - 1][0] and not ops[i + 1][0] and tick == ops[i + 1][1]
            assert (tick * clock.TICK - ops[i - 1][1]) / clock.HZ >= 1000
            # Truncate the stream immediately before the replacement. Leave
            # enough dates at the end to validate the old curve at full rest.
            prior = ops[:i] + [ops[i + 1]] + [(0, m, 1, 0, 0, 0) for m in range(tick + 1, tick + 100)]
            yield a, ops, prior


def evaluate(folder, program):
    cases = list(replacements(folder))
    data = list(clock.evaluate([op for _, v, t in cases for op in (v, t)], program))
    for (a, _, _), actual, old in zip(cases, data[::2], data[1::2]):
        idx = int(a["tick"]) - actual[0]["tick"]
        assert actual[idx]["R"]["early"] > old[idx]["R"]["early"] > old[idx - 1]["R"]["early"]
        assert actual[idx]["R"]["accepted"] == old[idx]["R"]["accepted"] + 1
        assert old[idx]["R"]["animated"] and not old[idx]["R"]["call"]
        p, b, c, d = [
            x["R"]["q"] / 65536.0 for x in [actual[idx - 1], old[idx], actual[idx], actual[idx + 1]]
        ]
        # First visible pose B comes from the previously installed curve,
        # followed by D at the next date on the intended timeline.
        yield dict(
            **{k: a[k] for k in "group name phase gap shift tick packet lead_us".split()},
            before=p,
            installed=b,
            intended=c,
            following=d,
            error_px=abs(displacement(c, b)),
            step_px=abs(displacement(d, b)),
            reverse=int(displacement(b, p) * displacement(d, b) < 0),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=HERE / "cutoff")
    parser.add_argument("--write", action="store_true")
    opt = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Use assertions")
    with TemporaryDirectory() as tmp:
        rows = list(evaluate(opt.folder, cover.compile_owner(Path(tmp) / "G", "G")))
    assert len(rows) == 11
    compare.table(opt.folder / "replacements.csv", rows, opt.write)
    print(
        len(rows),
        "replacements, worst difference",
        max(r["error_px"] for r in rows),
        "px, largest next step",
        max(r["step_px"] for r in rows),
        "px, reversals",
        sum(r["reverse"] for r in rows),
    )
