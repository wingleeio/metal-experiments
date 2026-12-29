"""Small, read-only review of late-motion, admission and energy evidence."""

import csv
from statistics import median

if __package__:
    from .recordings import recorded_chips
else:
    from recordings import recorded_chips


def table(file):
    with file.open() as f:
        return list(csv.DictReader(f))


def device(root, key, name, study="power"):
    totals = table(root / study / key / "totals.csv")
    (verdict,) = table(root / study / key / "summary.csv")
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
    if study == "guarded":
        return
    costs = table(root / "narrow" / ("cost-" + key) / "trials.csv")
    pair = [[r for r in costs if r["arm"] == k] for k in "RN"]
    assert all([int(t["block"]) for t in branch] == list(range(1, 9)) for branch in pair)
    memory = median(float(a["end_mib"]) - float(b["end_mib"]) for a, b in zip(*pair))
    counts = [int(sumcol(g, "past_period")) for g in pair]
    print(f"  Smaller vs full cache saved {memory:.2f} MiB   late {counts[0]} → {counts[1]} of 9,720")


def final_pass(root):
    print("\nMetal output textures. The control changes by study. Compare rows within a group.")
    print("CPU and GPU are ms over one replay. Power covers all clients. Memory is process MiB.")
    print("Normal and stress misses count skips and completions after 8.33 ms.")
    groups = (
        ("Direct", "direct", "NFXD", ("Local CA", "Page", "Packed", "Dictionary")),
        ("Queue", "slots", "DXMZ", ("Dict", "Packed", "Dict 4", "Packed 4")),
        ("Encoder", "dispatch", "FDTK", ("Page draw", "Dict draw", "Page write", "Dict write")),
        ("Component", "component", "FXAP", ("Page", "Packed", "Page API", "Packed API")),
        ("Viewport", "views", "FVDC", ("Page", "Alias", "Draw twice", "Alias+draw")),
        ("Column", "columns", "FPLB", ("Page", "Packed", "Column map", "Strips")),
        ("Copy", "copy", "FCHK", ("Page draw", "Compute", "Whole blit", "Dictionary")),
        ("Input", "contact", "FRIL", ("Page draw", "On callback", "On input", "Latter half")),
        ("Output", "consume", "FPBT", ("Page draw", "Private", "Ring blit", "Ring draw")),
        ("Ring", "ring", "FSRD", ("Page draw", "Full page", "One ring", "Two rings")),
        ("Edges", "edges", "FASD", ("Page draw", "Early", "One backing", "Two buffers")),
        ("Cadence", "entry", "FQLA", ("Page draw", "Staged", "One paint", "Early")),
        ("Paint", "lean", "FQLA", ("Page draw", "Staged", "One paint", "Early")),
        ("Precompute", "batch", "FQPB", ("Page draw", "Current", "One ahead", "Two ahead")),
        ("Ending", "candidate", "FTVQ", ("Page draw", "Page write", "Alias draw", "Alias write")),
    )
    for label, path, keys, names in groups:
        print(
            f"\n  {label:<9} Output         CPU     GPU     mW     End    Peak   Miss/9720  Stress/4860"
        )
        for chip, name in (("m4", "M4 Pro"), ("m5", "M5 Max")):
            if chip not in recorded_chips(path):
                continue
            folder = (root.parents[1] / "engine" if path == "component" else root / path) / chip
            if path in (
                "views",
                "columns",
                "candidate",
                "batch",
                "lean",
                "entry",
                "edges",
                "ring",
                "consume",
                "contact",
                "copy",
            ):
                folder = root.parents[1] / "engine" / path / chip
            runs = table(folder / "trials.csv")
            rows = table(folder / "summary.csv")
            assert len(runs) == 48 and len(rows) == 8
            for k, tag in zip(keys, names):
                aggregate = next(r for r in rows if r["arm"] == k and r["scenario"] == "normal")
                counts = []
                for clock, size in (("normal", 8), ("stress", 4)):
                    selected = [r for r in runs if r["arm"] == k and r["scenario"] == clock]
                    assert [int(r["block"]) for r in selected] == list(range(1, size + 1))
                    for r in selected:
                        assert int(r["missed"]) == int(r["skipped"]) + int(r["late"])
                        assert (
                            int(r["submitted"]) + int(r["skipped"]) - int(r["retry_submitted"]) == 1215
                        )
                    counts.append(sum(int(r["missed"]) for r in selected))
                normal = [r for r in runs if r["arm"] == k and r["scenario"] == "normal"]

                def cost(field):
                    value = median(float(r[field]) for r in normal)
                    assert abs(value - float(aggregate[field])) < 0.00002
                    return value

                mw = sum(float(r["gpu_mj"]) for r in normal) / sum(float(r["seconds"]) for r in normal)
                assert abs(mw - float(aggregate["pooled_mw"])) < 0.003
                assert counts[0] == int(aggregate["missed"])
                print(
                    f"  {name:<9} {tag:<11} {cost('cpu_ms'):6.1f} {cost('gpu_ms'):7.1f} {mw:6.1f}"
                    f" {cost('end_mib'):7.1f} {cost('peak_mib'):7.1f} {counts[0]:>8} {counts[1]:>12}"
                )
    print("Direct compares local composition with drawing once per request from a prepared source.")
    print("Queue uses Metal 4 for the rows marked 4. Encoder uses a compute pass for each write.")
    print("Component compares the reusable API with the same original full and packed draws.")
    print("Viewport tests handing off a read-only texture and the cost of drawing from it.")
    print("Column compares packed-page addressing with a map or instanced vertical strips.")
    print("Ending uses the bounded 0.4 px rule on all rows. Alias skips GPU work on whole pixels.")
    print(
        "Paint compares the staged source with the direct paint. Early offers one extra position on autonomous motion."
    )
    print(
        "Precompute prepares known fractional movement in the current command. Every unused image is charged."
    )
    print(
        "Edges paints with Metal once. One backing and Two buffers patch differing pixels on the CPU."
    )
    print("Ring keeps the viewport plus its wrap copy. Input measures publication before the callback.")
    print("Output and Copy charge the final GPU write. Each input miss still counts in this table.")
    print("Each group has separate runs on a shared power meter. All launches are included.")


def ending_review(root):
    folder = root.parents[1] / "engine/finish"
    rows = table(folder / "data/stops.csv")
    assert len(rows) == 4 * 312
    print("\nStop comparison using earlier presentation opportunities in ms.")
    print("Only the original positions were presented. Other rows are estimates from the same clocks.")
    groups = {}
    five = table(folder.parent / "five/data/stops.csv")
    rows.extend(r for r in five if r["path"] == "five")
    for k in ("extended", "taper", "bounded", "five", "half"):
        group = [r for r in rows if r["path"] == k]
        groups[k] = group
        assert len(group) == 312 and all(int(r["resolved"]) for r in group)
        dates = [float(r["exact_ms"]) for r in group if r["group"] == "direct"]
        assert len(dates) == 4
        print(f"  {k:<10} " + " ".join(f"{n:7.2f}" for n in dates) + f"     worst {max(dates):7.2f}")
    for prior in ("extended", "taper"):
        a, b = groups[prior], groups["bounded"]
        assert all((x["trial"], x["leg"]) == (y["trial"], y["leg"]) for x, y in zip(a, b))

        def count(name, sign):
            return sum((float(y[name]) - float(x[name])) * sign > 0.000001 for x, y in zip(a, b))

        print(
            f"  Bounded vs {prior} for 312 ends   {count('exact_ms', -1)} earlier   {count('exact_ms', 1)} later   {count('last_step_px', 1)} larger last steps"
        )
    test = next(
        r
        for r in table(folder / "shifted/summary.csv")
        if r["arm"] == "bounded" and r["group"] == "all"
    )
    print(
        f"  Shifted 120 Hz test vs guarded   {test['stops']} endings   {test['earlier']} earlier   {test['later']} later   {test['longer_hold']} longer holds"
    )

    delta = table(folder.parent / "five/data/comparison.csv")
    assert len(delta) == 312
    print(
        f"  Five vs bounded   {sum(float(r['ms']) < 0 for r in delta)} earlier   {sum(int(r['larger_final']) for r in delta)} larger last steps"
    )
    layer = table(folder / "handoff/endpoints.csv")
    stopped = [r for r in layer if r["scenario"].split("-")[1] in ("5", "10", "20", "50")]
    assert len(stopped) == 32
    print(
        f"  Bounded on local layers after 5–50 ms stalls   {sum(int(r['added']) <= 0 for r in stopped)}/32 on schedule   slowest {max(float(r['exact_ms']) for r in stopped):.3f} ms"
    )
    print("\nLocal changed images in the last 250 ms through rest at 120 Hz.")
    print(
        "Each row includes 32 ordinary stops across eight processes. Availability uses CPU return and GPU completion."
    )
    for r in table(root.parents[1] / "lab/playout/summary.csv"):
        if (
            r["study"]
            in ("candidate", "batch", "lean", "entry", "edges", "ring", "consume", "contact", "copy")
            and r["width"] == "250"
            and r["budget"] == "period"
            and r["scenario"] == "normal"
        ):
            print(
                f"  {r['chip']} {r['study']:<9} {r['arm']}   changes lost {r['lost']:>2}   longer holds {r['longer']:>2}   later stops {r['slower']:>2}   peak {float(r['peak']):.3f} px"
            )


def residency(root):
    print("\nThree repeated offscreen comparisons. Draw → staged views and compute, 24 pairs per GPU.")
    print(
        "Whole uses only moving runs of at least one second on integer origins. Activity and power cover all GPU clients."
    )
    rows = [r for r in table(root.parents[1] / "lab/residency/summary.csv") if r["study"] == "all"]
    assert len(rows) == 4 and all(r["arm"] == "Q" and r["pairs"] == "24" for r in rows)
    for r in rows:
        name = "Whole" if r["scope"] == "whole" else "All  "
        print(
            f"  {r['chip']} {name}   commands {r['ref_commands']} → {r['test_commands']}"
            f"   misses {r['ref_missed']} → {r['test_missed']} of {r['ref_requests']}"
            f"   active {float(r['ref_active_pct']):.2f}% → {float(r['test_active_pct']):.2f}%"
            f"   mW {float(r['ref_gpu_mw']):.2f} → {float(r['test_gpu_mw']):.2f}"
        )


def wake_cost(root):
    print("\nOne-second idle and eight local requests. Each row has 12 independent wakeups.")
    print("Hot keeps the queue. New replaces it. Bridge uses shared textures during GPU startup.")
    print("Cost is per wakeup. The extra priming command counts. Positions exclude downstream display.")
    for chip, name in (("m4", "M4 Pro"), ("m5", "M5 Max")):
        directory = root.parents[1] / "engine" / "wake" / chip
        cases = table(directory / "processes.csv")
        frames = table(directory / "samples.csv")
        print(f"{name:<8}     Idle MiB  Peak MiB   CPU ms   GPU ms  Worst first ms   Missed/96")
        assert len(cases) == 72 and len(frames) == 576
        for format_name, arm in (("Page", "A"), ("Pack", "P")):
            for mode, label in (("H", "Hot"), ("E", "New"), ("B", "Bridge")):
                group = [r for r in cases if r["arm"] == arm + mode]
                assert [int(row["block"]) for row in group] == list(range(1, 13))
                early = []
                misses = 0
                times = []
                for row in group:
                    matches = [
                        x for x in frames if x["arm"] == row["arm"] and x["block"] == row["block"]
                    ]
                    assert [int(x["index"]) for x in matches] == list(range(8))
                    gpu = float(row["prime_end"]) - float(row["prime_start"])
                    for index, k in enumerate(matches):
                        start, finish = float(k["gpu_start"]), float(k["gpu_end"])
                        assert finish >= start and k["route"] in ("B", "G", "S")
                        gpu += finish - start
                        delay = max(finish, float(k["returned"])) - float(k["due"])
                        misses += k["route"] == "S" or delay > 1 / 120
                        if not index and k["route"] != "S":
                            early.append(1000 * delay)
                    times.append(gpu * 1000)

                def med(key):
                    return median(float(x[key]) for x in group)

                print(
                    f"{format_name} {label:<7} {med('idle') / 2**20:7.1f}  {med('peak') / 2**20:8.1f}"
                    f"  {1000 * med('cpu'):7.2f} {median(times):8.2f} {max(early, default=float('nan')):15.3f} {misses:11}"
                )


def uninterrupted(root):
    print("\nGuarded handoff vs same-position redraw. Uninterrupted gestures on a local GPU.")
    print("Paired median changes in 16 blocks. Pooled whole-GPU power counts all clients.")
    for chip, name in (("m4", "M4 Pro"), ("m5", "M5 Max")):
        folder = root / "continuous" / chip
        trials = table(folder / "trials.csv")
        ends = table(folder / "ends.csv")
        (decision,) = table(folder / "decision.csv")
        groups = [[r for r in trials if r["arm"] == k] for k in "SR"]
        for g in groups:
            assert [int(x["block"]) for x in g] == list(range(1, 17))
            assert all(int(r["frames"]) == 1215 and int(r["events"]) == 1129 for r in g)
        assert all(r["phase"] == s["phase"] for r, s in zip(*groups))

        def sumcol(key):
            return [sum(float(x[key]) for x in g) for g in groups]

        def delta(key):
            z = median(100 * (float(b[key]) / float(a[key]) - 1) for a, b in zip(*groups))
            assert abs(z - float(decision[key])) < 0.002
            return z

        power = [a / b for a, b in zip(sumcol("gpu_mj"), sumcol("seconds"))]
        assert abs((power[1] - power[0]) - float(decision["pooled_mw"])) < 0.002
        missed = [int(v) for v in sumcol("past_period")]
        print(
            f"{name}   CPU {delta('cpu_ms'):+.1f}%   GPU {delta('gpu_ms'):+.1f}%   memory {delta('end_mib'):+.1f}%   process energy {delta('process_mj'):+.1f}%"
        )
        print(
            f"  GPU power {power[0]:.2f} → {power[1]:.2f} mW   late {missed[0]} → {missed[1]} of 19,440"
        )
        times = [float(r["exact_ms"]) for r in ends if r["arm"] == "R"]
        assert len(times) == 64
        print(
            f"  Guarded exact stops, local texture only   median {median(times):.2f} ms   longest {max(times):.2f} ms"
        )
        print(
            f"  All four costs lower in {decision['four']}/16 pairs, {decision['no_more_late']}/16 with no more late images."
        )
        print(
            "  Resource test",
            "passed" if int(decision["cost_pass"]) else "failed",
            "  Timing test",
            "passed" if int(decision["timing_pass"]) else "failed",
        )


def latest(root):
    engine = root.parents[1] / "engine"
    print(
        "\nOffscreen checks. Only the earlier window studies measured screen presentation.\nInitial preparation on M5 Max."
    )
    page = table(engine / "page/m5/summary.csv")
    assert {r["arm"] for r in page} == set("GNCD")
    for r in page:
        label = {"G": "GPU full", "C": "CPU full", "N": "GPU bands", "D": "CPU bands"}[r["arm"]]
        print(
            f"  Retained {label:10}   startup CPU {float(r['cpu_ms']):5.2f} ms   "
            f"process {float(r['energy_nj']) / 1e6:6.2f} mJ   peak {float(r['peak']) / 2**20:.2f} MiB"
        )
    rows = table(engine / "shared/m5/summary.csv")
    for key, label in (("D", "One GPU paint"), ("T", "Streamed rows")):
        v = {r["stage"]: r for r in rows if r["method"] == key}
        print(
            f"  {label:16}   peak before GPU reader {float(v['ready']['peak_mib']):6.2f} MiB   "
            f"through reader {float(v['consumed']['peak_mib']):6.2f} MiB"
        )
    r = next(
        r
        for r in table(engine / "contact/m5/contact.csv")
        if r["arm"] == "I" and r["scenario"] == "stall"
    )
    print(
        f"  Shared event loop   {r['contact_missed']} misses, {r['recovered']} offered earlier, "
        f"{r['contact_after_deadline']} packets received after the deadline."
    )
    print("\n  Local layer compositor on M5 Max. Times cover the entire replay.")
    print(
        "  Method       Missed   Stress     CPU ms    GPU ms    End MiB   Peak MiB   Proc mJ   GPU mW"
    )
    comp = engine / "composed/m5"
    values = {(v["scenario"], v["arm"]): v for v in table(comp / "summary.csv")}
    assert len(values) == 8
    for k, label in (("S", "Redraw"), ("G", "GPU full"), ("C", "CPU full"), ("D", "CPU bands")):
        row = values["normal", k]
        assert int(row["requests"]) == 9720 and int(values["stress", k]["requests"]) == 4860
        print(
            f"  {label:12} {row['missed']:>6} {values['stress', k]['missed']:>8}"
            + "".join(
                f"{float(row[f]):10.2f}"
                for f in ("cpu_ms", "gpu_ms", "end_mib", "peak_mib", "process_mj", "actual_pooled_mw")
            )
        )
    print("  Whole GPU includes other clients. The power check is separate from process energy.")
    for v in table(comp / "paired.csv"):
        if v["reference"] == "S":
            verdict = "passed" if int(v["full_power"]) else "failed"
            print(
                f"    S to {v['arm']}    {v['energy_lower']}/8 lower GPU energy    power check {verdict}"
            )
    print("\n  Final texture with three targets. Misses out of 9,720 ordinary and 4,860 stalled dates.")
    print("  Held counts lost momentum changes. Contact is scheduled arrival to local readiness.")
    print(
        "  CPU, GPU, peak footprint and device power are from ordinary runs. Reports use synthetic input dates"
    )
    print(
        "  from the fixture on a controlled replay clock. Only the older window tests measured presentation."
    )
    series = [
        (
            "M5 Max · separate observer",
            engine / "lane/m5",
            dict(A="Shared", B="Separate", E="All packets", W="Cutoff"),
        ),
        (
            "M5 Max · adaptive input",
            engine / "merge/m5",
            dict(B="On date", E="All packets", W="Cutoff", M="Adaptive"),
        ),
    ]
    for chip in recorded_chips("delivery"):
        label = {"m4": "M4 Pro", "m5": "M5 Max"}[chip]
        series.append(
            (
                label + " · input and renderer",
                engine / "delivery" / chip,
                dict(F="Page date", M="Page adaptive", K="Dict date", D="Dict adaptive"),
            )
        )
    repeat = engine / "delivery/m5-repeat"
    if repeat.exists():
        series.append(("M5 Max · separate repeat", repeat, series[-1][2]))
    for chip in recorded_chips("mapped"):
        label = {"m4": "M4 Pro", "m5": "M5 Max"}[chip]
        series.append(
            (
                label + " · unified memory, independent copies and read-only views",
                engine / "mapped" / chip,
                dict(M="Page adaptive", D="Dict adaptive", R="Leased view", C="CPU copy"),
            )
        )
    for title, folder, names in series:
        print("\n  " + title)
        print(
            "  Method         Miss  Stall Held O/S  Contact ms    CPU ms    GPU ms   Peak MiB    GPU mW"
        )
        results = {(r["scenario"], r["arm"]): r for r in table(folder / "summary.csv")}
        paths = {(r["scenario"], r["arm"]): r for r in table(folder / "motion.csv")}
        assert len(results) == len(paths) == 8
        for k, name in names.items():
            a, b = results["normal", k], results["stall", k]
            u, v = paths["normal", k], paths["stall", k]
            assert int(u["changes"]) == 5256 and int(v["changes"]) == 2628
            assert int(a["missed"]) == int(a["contact_missed"]) + int(a["momentum_missed"])
            print(
                f"  {name:14} {a['missed']:>4} {b['missed']:>6} {u['held']:>4}/{v['held']:<3} "
                f"{float(a['contact_age_ms']):10.3f} {float(a['cpu_ms']):9.2f} {float(a['gpu_ms']):9.2f} "
                f"{float(a['peak_mib']):10.2f} {float(a['gpu_mw']):9.2f}"
            )
        if "D" in names:
            left, right = ("M", "C") if "C" in names else ("F", "D")
            if right == "C":
                print(
                    "  Views lease a read-only ring. The CPU copy replaces a complete, writable image."
                )
                print(
                    "  No timed application GPU work on these two producers. The display consumer is separate."
                )
            primary = next(
                z for z in table(folder / "verdicts.csv") if z["control"] == left and z["test"] == right
            )
            print(
                f"  {left} to {right}   "
                + "   ".join(
                    f"{k} {'pass' if int(primary[k]) else 'fail'}"
                    for k in ("cost", "motion", "contact", "power", "targets")
                )
            )
            channels = {
                v["channel"]: v
                for v in table(folder / "meters.csv")
                if v["control"] == left and v["test"] == right
            }
            assert set(channels) == {"gpu", "alt_gpu"}
            for key, desc in (("gpu", "Main"), ("alt_gpu", "Secondary")):
                v = channels[key]
                if v["lower"] == "":
                    print(f"  {desc} GPU counter unavailable. Two-counter power saving unproved.")
                else:
                    print(
                        f"  {desc} GPU counter   lower energy in {v['lower']}/8 pairs"
                        f"   pooled change {float(v['pooled']):+.1f} mW"
                    )
        last = next(reversed(names))
        stalled = results["stall", last]
        print(
            f"  {names[last]} under stalls   {stalled['callback_missed']} late callbacks    "
            f"{stalled['ready_despite_late']} textures still ready    {paths['stall', last]['late']} late stops"
        )
    print("  No on-screen or cross-application performance verdict follows from this test.")


def describe(root):
    latest(root)
    uninterrupted(root)
    print("\nWhole-GPU power at matched work, including quiet sections and other GPU clients.")
    print("Groups of four use two copies per method. CPU and GPU are paired changes.")
    for k, n in (("m4", "M4 Pro"), ("m5", "M5 Max")):
        device(root, k, n)
    print("\nGuarded handler against the same-position redraw, separate 16-round test.")
    for k, n in (("m4", "M4 Pro"), ("m5", "M5 Max")):
        device(root, k, n, "guarded")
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
    ending_review(root)
    final_pass(root)
    residency(root)
    wake_cost(root)
    print("Only the first window comparison contains physical presentation timestamps.")
