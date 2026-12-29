"""Validate all output textures, decisions, costs and the combined delivery gates."""

from __future__ import annotations
import argparse, gzip, json, sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.delivery.run import PARAMS, HERE, measure, sha
from engine.lane import report as base
from engine.lane.meters import energy

PAIRS = ("FD", "MD", "KD", "FK", "FM", "MK")


def verify(folder, ref, write, *, params=PARAMS, comparisons=PAIRS):
    arms = params["arms"]
    labels = dict(
        F="Full on date",
        M="Full adaptive",
        K="Dict on date",
        D="Dict adaptive",
        R="Leased view",
        C="CPU copy",
    )
    leading, candidate = comparisons[0]
    meta, tapes, samples = measure.bundle(folder, ref, **params)
    late = []
    stalled = []
    records = []
    readings = []
    decisions = []
    prev = 0.0
    for g, b, phase, k in params["plan"]():
        key = dict(scenario=g, block=b, arm=k)
        tag = f"{g}-{b}-{k}"
        p = folder / (tag + ".log.gz")
        assert sha(p) == meta["logs"][tag]
        method = "M" if k in "MDRC" else "B"
        with gzip.open(p, "rt") as stream:
            h = json.loads(stream.readline())
            assert prev < h["start"]
            prev = h["end"]
            readings.append(dict(**key, **base.power(samples, h["start"], h["end"])))
            raw = stream.read()
            writes = base.numeric(raw.split("CALLBACKS\n")[0])
            if method == "M":
                receipts = base.numeric(raw.split("EVENTS\n")[1])
                expected = measure.policy(tapes[g], receipts, h["zero"])
                assert expected == [(r["tick"], r["packet"], r["q"], r["source"]) for r in writes]
                decisions.append(
                    dict(
                        **key,
                        offered=len(expected) - 659,
                        suppressed=1455 - len(expected),
                        timer=sum(r["source"] == 1 for r in writes),
                        immediate=sum(r["source"] == 2 for r in writes),
                    )
                )
        data = base.check_log(
            p,
            key,
            phase,
            tapes[g],
            samples,
            late,
            stalled,
            method=method,
            painted=k in "FM",
            cpu_write=k in "CR",
        )
        records.append({f: round(v, 6) if isinstance(v, float) else v for f, v in data.items()})
    assert len(stalled) == 22 * 16 and len(decisions) == 12 * sum(k in "MDRC" for k in arms)
    base.summarize(folder, records, stalled, late, write, arms, comparisons)
    meters = list(energy(readings, comparisons))
    for name, rows in (("decisions", decisions), ("meters", meters), ("channels", readings)):
        # Use the same columns if one ancillary channel was unavailable.
        names = sorted({k for r in rows for k in r})
        base.output(folder / (name + ".csv"), [{k: r.get(k, "") for k in names} for r in rows], write)

    def ordinary(name):
        return [
            r for r in base.read((folder / (name + ".csv")).read_text()) if r["scenario"] == "normal"
        ]

    results = {r["arm"]: r for r in ordinary("summary")}
    motion = {r["arm"]: r for r in ordinary("motion")}
    pairs = ordinary("paired")
    verdicts = []
    for a, b in comparisons:
        x, y = results[a], results[b]
        delta = {r["metric"]: float(r["percent"]) for r in pairs if (r["control"], r["test"]) == (a, b)}
        if a in "CR" and b in "CR":
            assert "gpu_ms" not in delta and float(x["gpu_ms"]) == float(y["gpu_ms"]) == 0
            # No additional saving from an already idle GPU writer.
            delta["gpu_ms"] = 0.0
        cheaper = all(
            delta[f] < 0 for f in ("cpu_ms", "gpu_ms", "process_mj", "footprint_mib", "peak_mib")
        )
        smooth = int(y["missed"]) <= int(x["missed"]) and all(
            float(motion[b][h]) <= float(motion[a][h]) for h in ("held", "peak", "late", "held_250")
        )
        faster = float(y["contact_age_ms"]) < float(x["contact_age_ms"])
        both = sum(v["passed"] for v in meters if v["control"] == a and v["test"] == b) == 2
        timing = (
            int(y["missed"]) < 9720 * 0.001
            and float(y["p99_cpu_us"]) < 300
            and float(y["p99_gpu_us"]) < 500
        )
        verdicts.append(
            dict(
                control=a,
                test=b,
                cost=int(cheaper),
                motion=int(smooth),
                contact=int(faster),
                power=int(both),
                targets=int(timing),
                all_passed=int(cheaper and smooth and faster and both and timing),
            )
        )
    base.output(folder / "verdicts.csv", verdicts, write)
    print("\n" + meta["machine"] + " · 120 Hz · final offscreen texture")
    print("Each method received 9,720 ordinary requests and 4,860 requests with interrupted callbacks.")
    print(
        "Method            CPU ms   GPU ms   Peak MiB   GPU mW   Contact ms   Missed   Holds   Last 250 ms"
    )
    for k in arms:
        name = labels[k]
        x = results[k]
        u = motion[k]
        print(
            f"{name:15} {float(x['cpu_ms']):8.2f} {float(x['gpu_ms']):8.2f} {float(x['peak_mib']):10.2f}"
            f" {float(x['gpu_mw']):8.2f} {float(x['contact_age_ms']):12.3f}"
            f" {x['missed']:>8} {u['held']:>7} {u['held_250']:>13}"
        )
    print("The last two columns count held momentum changes. The table covers ordinary runs.")
    print("Contact includes production through local readiness. Power includes all device clients.")
    if "R" in arms:
        print("Only the leased view is read-only. Both CPU producers have no timed GPU writes.")
        print("All four audits used a real GPU. No downstream reader is charged during timing.")
    print(f"\nPaired changes from {labels[leading]} to {labels[candidate]}")
    primary = {r["metric"]: r for r in pairs if r["control"] == leading and r["test"] == candidate}
    for field, label in (
        ("cpu_ms", "CPU"),
        ("gpu_ms", "GPU"),
        ("peak_mib", "Peak memory"),
        ("footprint_mib", "End memory"),
        ("process_mj", "Process energy"),
        ("gpu_mw", "GPU power"),
        ("contact_age_ms", "Contact"),
    ):
        r = primary[field]
        print(f"  {label:16} {float(r['percent']):+7.2f}%    lower in {r['lower']}/8 pairs")
    d = results[candidate]
    print(
        f"Worst ordinary P99  CPU {float(d['p99_cpu_us']):.1f} µs (goal <300)   GPU {float(d['p99_gpu_us']):.1f} µs (goal <500)"
    )
    print(
        "Ordinary candidate  "
        + "   ".join(
            key + " " + ("pass" if verdicts[0][key] else "fail")
            for key in ("cost", "motion", "contact", "power", "targets")
        )
    )
    obs = next(
        r
        for r in base.read((folder / "summary.csv").read_text())
        if r["arm"] == candidate and r["scenario"] == "stall"
    )
    print(
        f"With observer delays, {candidate} missed {obs['missed']} texture deadlines and {obs['callback_missed']} callbacks were late."
    )
    print(
        "A verified run can still fail performance targets. This test ends before screen presentation."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", nargs="?", type=Path, default=HERE / "m5")
    cli.add_argument("--reference", type=Path, default=HERE.parent / "copy/m5")
    cli.add_argument("--write", action="store_true")
    a = cli.parse_args()
    verify(a.output, a.reference, a.write)
