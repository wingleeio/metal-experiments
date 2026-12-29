"""Check the cutoff against the old installation times and look for larger first movements."""

from __future__ import annotations
import argparse, csv, math, sys, subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.phase import compare, cover
from surface.arrival.phase.prepare import HERE
from surface.arrival import clock
from surface.bands.run import displacement


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def durations(chip):
    observations = read(HERE.parent / "cost" / chip / "install.csv")
    data = sorted(
        float(t["offered_us"]) - float(t["delay_us"]) - float(t["released_us"])
        for t in observations
        if t["arm"] == "R"
    )
    assert len(data) == 200 and min(data) > 0
    return data


def ceiling(data):
    return 10 * math.ceil((data[197] + 350.0) / 10.0)


def test_owner(folder, us):
    b = cover.compile_owner(folder, "G")
    if us != 1000:
        src = folder / "Arrival.h"
        original = src.read_text()
        assert original.count("target - now < .001 ") == 1
        src.write_text(original.replace("target - now < .001 ", f"target - now < {us}.e-6 "))
        subprocess.run(
            [
                "cc",
                "-O3",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                f"-I{folder}",
                folder / "replay.c",
                "-lm",
                "-o",
                b,
            ],
            check=True,
        )
    return b


def observations(steps, ops):
    delivered = {p[2]: p[1] for p in ops if p[0]}
    old = 0
    for index, row in enumerate(steps):
        host = row["R"]
        if host["early"] == old:
            continue
        assert host["early"] > old
        old = host["early"]
        us = (row["tick"] * clock.TICK - delivered[host["accepted"]]) / 120.0
        if us <= 0 or us > 1000.00001 or host["call"] or not host["animated"]:
            continue
        assert 0 < index < len(steps) - 1
        left, center, right = [r["R"]["q"] / 65536 for r in steps[index - 1 : index + 2]]
        yield dict(
            tick=row["tick"],
            packet=host["accepted"],
            lead_us=us,
            first=abs(displacement(center, left)),
            merged=abs(displacement(right, left)),
            replaced=int(steps[index + 1]["R"]["accepted"] != host["accepted"]),
        )


def sets():
    for name in ("first", "second", "third"):
        rows = read(HERE / "boundary" / (name + ".csv"))
        key = lambda r: (r["name"], int(r["phase_us"]), int(r["delay_ms"]), int(r["shift_us"]))
        group = {}
        for r in rows:
            if r["arm"] not in "RG":
                continue
            group.setdefault(key(r), {}).setdefault(r["arm"], []).append(r)
        assert len(group) == 320
        for signature, results in group.items():
            yield name, signature, results


def test(folder, write=False):
    if not __debug__:
        raise RuntimeError("Use assertions")
    if write:
        folder.mkdir(parents=True, exist_ok=True)
    times = [durations(chip) for chip in ("m4", "m5")]
    cuts = [1000, ceiling(times[0]), ceiling(times[1]), 1]
    assert cuts == [1000, 860, 530, 1]
    changes = []
    detail = []
    with TemporaryDirectory() as d:
        bins = {k: test_owner(Path(d) / str(k), k) for k in cuts}
        for k, b in bins.items():
            assert len(clock.phases(b)) == 96
        cases = list(sets())
        for offset in range(0, len(cases), 4):
            block = cases[offset : offset + 4]
            tapes = [compare.shifted(*params) for _, params, _ in block]
            for k, b in bins.items():
                for (group, params, ref), ops, rows in zip(block, tapes, clock.evaluate(tapes, b)):
                    name, phase, gap, shift = params
                    info = dict(group=group, name=name, phase=phase, gap=gap, shift=shift, cutoff=k)
                    for mark in observations(rows, ops):
                        lead = mark["lead_us"]
                        mark.update(
                            {
                                f"{key}_{guard}": sum(a + guard > lead for a in t)
                                for key, t in zip(("m4", "m5"), times)
                                for guard in (0, 350)
                            }
                        )
                        detail.append(dict(**info, **mark))
                    for j, spec in enumerate(compare.leg_data(name)):
                        r = ref["R"][j]
                        g = ref["G"][j]
                        score, _ = compare.leg(rows, spec, phase)
                        diff = score["tick"] - int(g["tick"])
                        delta = score["max_hold"] - int(g["max_hold"])
                        worse = int(g["max_hold"]) > int(r["max_hold"])
                        if k == 1000:
                            assert diff == 0 and delta == 0
                        changes.append(
                            dict(
                                **info,
                                leg=j + 1,
                                stop=score["tick"],
                                old_worse=int(worse),
                                new_worse=int(score["max_hold"] > int(r["max_hold"])),
                                vs_old=score["max_hold"] - int(r["max_hold"]),
                                delta=diff,
                                holds=delta,
                                jumps=score["large"],
                                reverse=score["reverse"],
                                added=score["tick"] - int(r["normal"]),
                            )
                        )
            if offset % 160 == 0:
                print(offset, "/", len(cases), flush=True)
    totals = []
    for k in cuts:
        a = [r for r in changes if r["cutoff"] == k]
        t = [r for r in detail if r["cutoff"] == k]
        assert len(a) == 3840
        totals.append(
            dict(
                cutoff=k,
                on_time=sum(r["added"] <= 0 for r in a),
                faster=sum(r["delta"] < 0 for r in a),
                slower=sum(r["delta"] > 0 for r in a),
                worse=sum(r["new_worse"] for r in a),
                recovered=sum(r["old_worse"] and not r["new_worse"] for r in a),
                new=sum(r["new_worse"] and not r["old_worse"] for r in a),
                longer=sum(r["holds"] > 0 for r in a),
                shorter=sum(r["holds"] < 0 for r in a),
                jumps=sum(r["jumps"] for r in a),
                reverse=sum(r["reverse"] for r in a),
                offers=len(t),
                first=max((r["first"] for r in t), default=0),
                merged=max((r["merged"] for r in t), default=0),
                over_one=sum(r["merged"] > 1 for r in t),
                **{key: sum(r[key] for r in t) for key in ("m4_0", "m5_0", "m4_350", "m5_350")},
            )
        )
        print(totals[-1])
    for name, records in (
        ("changed", [r for r in changes if r["old_worse"] or r["holds"] or r["delta"]]),
        ("edges", detail),
        ("summary", totals),
    ):
        compare.table(folder / (name + ".csv"), records, write)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=HERE / "cutoff")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    test(a.folder, a.write)
