"""Reconstruct the application draw and Core Animation consumer in each measured run."""

from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.composed.collect import (
    ARMS,
    FILES,
    BUILT,
    HERE,
    ROOT,
    regenerate,
    check_images,
    digest,
    schedule,
)
from engine.entry import response
from engine.lane.meters import energy as compare_energy
from engine.views import report as audit
from engine.views.report import base, direct, compare, sha, meter, power, union, ordering
from lab.playout.report import project

PAIRS = ("SG", "SC", "SD", "GC", "GD", "CD")


def per_run(p, m, tapes, rows, energy):
    focus = {k: project(direct.readcsv(p / (k + ".csv"))) for k in ARMS}
    dates = list(response.runs())
    ends = []
    late = []
    first = []
    sections = []
    paths = []
    for row in rows:
        key = {n: row[n] for n in ("scenario", "block", "arm")}
        g, n, k = key.values()
        audit.details(p, row, tapes[g], energy, ends, late, "", "")
        paths.append(response.one(p, m, row, focus[k], key, dates, first, sections))
        head, raw, events = base.read(p / f"{g}-{n}-{k}.log.gz")
        clocks = power(energy, head["start"], head["end"])
        row["alt_gpu_mw"] = clocks["alt_gpu_mw"]
        draws = []
        layers = []
        active = []
        all_work = []
        for r in raw:
            if r["code"]:
                assert not any(r[x] for x in ("app_start", "app_end", "layer"))
                continue
            assert r["submit"] <= r["layer"] <= r["returned"]
            layers.append((r["start"], r["end"]))
            work = [layers[-1]]
            if k == "S":
                assert r["submit"] <= r["app_start"] + base.EPS
                assert r["app_start"] < r["app_end"] <= r["end"] + base.EPS
                draws.append((r["app_start"], r["app_end"]))
                work.append(draws[-1])
            else:
                assert r["app_start"] == r["app_end"] == 0
            all_work.extend(work)
            active.append(union(work) * 1e6)
        assert row["submitted"] == len(layers)
        row.update(
            consumer_ms=row["gpu_ms"],
            producer_ms=union(draws) * 1000 if draws else 0.0,
            gpu_ms=union(all_work) * 1000,
            commands=len(draws) + len(layers),
            draws=len(draws),
            consumer_p99_us=row["gpu_p99_us"],
            gpu_p99_us=base.pct(active),
        )
        row["gpu_with_paint_ms"] = row["gpu_ms"] + row["paint_ms"]
        assert row["gpu_ms"] >= row["consumer_ms"] - 1e-6
        assert row["gpu_ms"] <= row["producer_ms"] + row["consumer_ms"] + 1e-6
        assert not row["gpu_waits"] and not row["waits"]
        if row["active_gpu_pct"] is None:
            row["active_gpu_pct"] = float("nan")
    return dict(ends=ends, late=late, first=first, sections=sections, paths=paths)


def ratios(rows, paired, channels):
    result = []
    for a, b in PAIRS:
        by = next(z for z in paired if z["reference"] == a and z["arm"] == b)
        for scenario in ("normal", "stress"):
            items = {
                k: [z for z in rows if z["arm"] == k and z["scenario"] == scenario] for k in (a, b)
            }
            assert [z["block"] for z in items[a]] == [z["block"] for z in items[b]]
            for metric in (
                "cpu_ms",
                "gpu_ms",
                "process_mj",
                "instructions",
                "peak_mib",
                "end_mib",
                "setup_cpu_ms",
                "setup_ms",
                "ready_mib",
                "gpu_mw",
                "alt_gpu_mw",
                "measured_gpu_mj",
                "cpu_with_setup_ms",
                "gpu_with_paint_ms",
                "through_submit_p99_us",
                "gpu_p99_us",
            ):
                pairs = [(x[metric], y[metric]) for x, y in zip(items[a], items[b])]
                assert all(x > 0 for x, _ in pairs)
                diff = [y - x for x, y in pairs]
                result.append(
                    dict(
                        scenario=scenario,
                        control=a,
                        test=b,
                        metric=metric,
                        lower=sum(d < 0 for d in diff),
                        first=median(diff[: len(diff) // 2]),
                        second=median(diff[len(diff) // 2 :]),
                        pct=median(100 * (y / x - 1) for x, y in pairs),
                    )
                )
        verdict = [
            r
            for r in result
            if r["control"] == a
            and r["test"] == b
            and r["scenario"] == "normal"
            and r["metric"] in ("gpu_mw", "alt_gpu_mw")
        ]
        by["full_power"] = int(
            by["passed"]
            and sum(z["passed"] for z in channels if z["control"] == a and z["test"] == b) == 2
            and len(verdict) == 2
            and all(max(v["first"], v["second"], v["pct"]) < 0 for v in verdict)
        )
    return result


def check(folder, write):
    m = json.loads((folder / "environment.json").read_text())
    assert m["sources"] == {n: sha(ROOT / n) for n in FILES}
    assert set(m["built"]) == set(BUILT) and all(
        len(bytes.fromhex(z)) == 32 for z in m["built"].values()
    )
    points, tapes = regenerate()
    assert m["inputs"] == {k: digest(schedule.encode(v)) for k, v in tapes.items()}
    data = {"pixels": list(check_images(folder, tapes))}
    for t in data["pixels"]:
        k = t["arm"]
        q = m["checks"][k]
        assert q["sha256"] == sha(folder / (k + ".csv")) and q["last"] == t["last"]
        assert q["width"] == (907 if k == "D" else 1531) and q["height"] == (961 if k == "S" else 3074)
        assert q["storage"] >= 4 * q["width"] * q["height"] * (2 if k == "S" else 1)
    if m["mode"] != "audit":
        rows = list(direct.trials(folder, m, points, tapes, lambda: ordering(ARMS), "SCD", view_arm=""))
        data.update(per_run(folder, m, tapes, rows, meter(folder)))
        data.update(trials=rows, summary=list(audit.summary(rows, ARMS)))
        if m["mode"] == "time":
            data["paired"] = list(direct.pairs(rows, PAIRS))
            data["meters"] = list(
                compare_energy([dict(r, energy_seconds=r["measured_seconds"]) for r in rows], PAIRS)
            )
            data["delta"] = ratios(rows, data["paired"], data["meters"])
        for row in data["summary"]:
            print(
                row["scenario"],
                row["arm"],
                *[
                    round(row[t], 3)
                    for t in (
                        "missed",
                        "cpu_ms",
                        "gpu_ms",
                        "process_mj",
                        "peak_mib",
                        "end_mib",
                        "actual_pooled_mw",
                        "max_submit_p99_us",
                        "max_gpu_p99_us",
                        "exact_max_ms",
                    )
                ],
            )
    for k, v in data.items():
        if v:
            compare.table(folder / (k + ".csv"), v, write)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", nargs="?", type=Path, default=HERE / "m5")
    cli.add_argument("--write", action="store_true")
    a = cli.parse_args()
    check(a.folder, a.write)
