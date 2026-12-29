"""Small, read-only review of late-motion, admission and energy evidence."""

import csv
from statistics import median


def table(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def device(root, key, name):
    totals = table(root / "power" / key / "totals.csv")
    (verdict,) = table(root / "power" / key / "summary.csv")
    pair = [[r for r in totals if r["arm"] == k] for k in "SR"]
    for g in pair:
        assert [int(r["round"]) for r in g] == list(range(1, 17))
        assert all(int(r["frames"]) == 2430 and int(r["events"]) == 2258 for r in g)

    def sumcol(group, field):
        return sum(float(r[field]) for r in group)

    power = [sumcol(g, "gpu_mj") / sumcol(g, "seconds") for g in pair]
    late = [int(sumcol(g, "late")) for g in pair]
    lower = sum(float(b["gpu_mj"]) < float(a["gpu_mj"]) for a, b in zip(*pair))
    passed = int(verdict["local"]) and lower >= 13 and power[1] < power[0]
    assert lower == int(verdict["lower_rounds"]) and bool(passed) == bool(int(verdict["overall"]))
    assert abs((power[1] - power[0]) - float(verdict["pooled_mw"])) < 0.001

    def change(field):
        return median(100 * (float(b[field]) / float(a[field]) - 1) for a, b in zip(*pair))

    print(
        f"{name}   {power[0]:.2f} → {power[1]:.2f} mW   {lower}/16 rounds lower   overall test {'passed' if passed else 'failed'}"
    )
    print(
        f"  CPU {change('cpu_ms'):+.1f}%   GPU {change('gpu_ms'):+.1f}%   late {late[0]} → {late[1]} of 38,880"
    )
    costs = table(root / "narrow" / ("cost-" + key) / "trials.csv")
    pair = [[r for r in costs if r["arm"] == k] for k in "RN"]
    assert all([int(t["block"]) for t in branch] == list(range(1, 9)) for branch in pair)
    memory = median(float(a["end_mib"]) - float(b["end_mib"]) for a, b in zip(*pair))
    counts = [int(sumcol(g, "past_period")) for g in pair]
    print(f"  Smaller vs full cache saved {memory:.2f} MiB   late {counts[0]} → {counts[1]} of 9,720")


def describe(root):
    print("\nWhole-GPU power at matched work, including quiet sections and other GPU clients.")
    print("Groups of four use two copies per method. CPU and GPU are paired changes.")
    for k, n in (("m4", "M4 Pro"), ("m5", "M5 Max")):
        device(root, k, n)
    print("\nRevised momentum owner on local 120 Hz clocks. These pauses are scripted.")
    ends = table(root / "admission/images/endpoints.csv")
    lead = [r for r in ends if r["scenario"].split("-")[1] in ("5", "10", "20", "50")]
    assert len(lead) == 32
    print(
        f"  {sum(int(x['added']) <= 0 for x in lead)}/32 stops on schedule   longest {max(float(x['exact_ms']) for x in lead):.2f} ms"
    )
    changes = [
        r
        for sample in ("first", "second", "third")
        for r in table(root / "phase/boundary" / (sample + "-summary.csv"))
        if r["arm"] == "G" and r["script"] == "all"
    ]

    def count(k):
        return sum(int(r[k]) for r in changes)

    assert count("n") == 3840
    print(
        f"  Shifted stops   {count('faster')} earlier   {count('slower')} later   {count('higher_last')} larger last steps"
    )
    jumps = table(root / "admission/images/jumps.csv")
    assert len(jumps) == 42
    peaks = [max(float(r["peak_250_px"]) for r in jumps if r["arm"] == k) for k in "RG"]
    print(f"  Peak step in the 21 selected problem cases   {peaks[0]:.3f} → {peaks[1]:.3f} px")
    print("\nRequest to local completion. All skips and completions over one period count as misses.")
    trials = table(root / "admission/data/trials.csv")
    assert len(trials) == 32
    for mode in ("normal", "stress"):
        print(f"  {mode:<8}    misses   skipped    stale   longest run   waits")
        for name, k in zip(("Previous", "Revised", "No wait", "Budget"), "RGNA"):
            reps = [x for x in trials if x["arm"] == k and x["scenario"] == mode]

            def total(q):
                return sum(int(r[q]) for r in reps)

            assert len(reps) == 4 and total("missed") == total("skipped") + total("late")
            print(
                f"  {name:<8} {total('missed'):>9} {total('skipped'):>9} {total('behind'):>8} {max(int(r['longest']) for r in reps):>12} {total('waits'):>7}"
            )
    print("Each row includes 4,860 requests. Stale counts dates without the requested completed image.")
    print("Only the first window comparison contains physical presentation timestamps.")
