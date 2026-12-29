"""Review archived measurements locally. No window, display link, GPU work or live input."""

from pathlib import Path
import argparse
import csv
import gzip
import json
import math
import sys
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lab"), str(ROOT / "scripts")]
import analyze
import continuous
import finish
import gesture
import paired_replay
import wake
from score import power, sha

CARDS = ROOT / "surface/baseline/data/cards"
ORDER = ["raw", "glide", "map", "extended", "surface"]
LABELS = ["Scroll", "Glide", "Short", "Smooth", "Surface*"]


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def reconstruct(folder=CARDS):
    if not __debug__:
        raise RuntimeError("Keep Python assertions enabled for the audit.")
    env = json.loads((folder / "environment.json").read_text())
    assert env["schedule"] == [ORDER] and env["suite"] == "local"
    assert {p.stem for p in folder.glob("*-*.json")} == {k + "-01" for k in ORDER}
    motion = folder / "motion.csv"
    digest = sha(motion)
    assert digest == sha(ROOT / "lab/fixtures/continuous.csv")
    events = gesture.packets(motion)
    assert len(events) == 1129
    images = {t["label"]: t for t in read_csv(folder / "images.csv")}
    assert set(images) == set(ORDER[:-1])
    results = []
    last = 0
    for label, title in zip(ORDER, LABELS):
        trial = label + "-01"
        m = json.loads((folder / (trial + ".json")).read_text())
        assert m["label"] == label and m["trial"] == trial and m["iteration"] == 1
        assert m["meter_status"] == 0 and m["motion_sha256"] == digest
        assert m["suite"] == "local" and m["inputs"] == len(events)
        assert (m["width"], m["height"], m["hz"], m["screen"]) == (1531, 961, 120, 1)
        assert m["visible_start"] and m["visible_end"] and not m["occlusions"]
        assert not m["exit_status"] and not m["errors"] and not m["unknown"] and not m["overflow"]
        assert last < m["epoch"] <= m["start"] < m["end"]
        last = m["end"]
        args = m["args"]
        assert "--cards" in args and analyze.arg(args, "--input", None) == "replay"
        assert analyze.arg(args, "--replay-motion", None) == "motion.csv"
        assert analyze.arg(args, "--driver", None) == ("surface" if label == "surface" else "split")
        assert ("--metal4" in args) == (label not in ("raw", "surface"))
        assert analyze.arg(args, "--mode", None) == {"raw": "retained", "glide": "glide-linear"}.get(
            label, "glide-map"
        )
        assert analyze.arg(args, "--filter", None) == {
            "raw": None,
            "glide": "paced",
            "map": "settle",
        }.get(label, "extend")
        assert ("--cadence" in args) == ("--reuse-first" in args) == (label in ("map", "extended"))
        assert bool(m.get("edge_width")) == (label == "surface")
        samples = folder / (label + ".energy.csv")
        assert sha(samples) == m["energy_sha256"]
        measured = power(
            [{k: float(v) for k, v in row.items()} for row in read_csv(samples)], m["start"], m["end"]
        )
        assert measured == m["power"] and measured["energy_coverage"] >= 0.8
        path = folder / (trial + ".csv.gz")
        assert sha(path) == m["trace_sha256"]
        with gzip.open(path, "rt") as f:
            rows = [{k: float(v) for k, v in t.items()} for t in csv.DictReader(f)]
        assert all(math.isfinite(n) for row in rows for n in row.values())
        checks, _ = analyze.analyze(m, rows)
        _, tails = gesture.trial(m, rows, events)
        active = list(paired_replay.active(m, rows, events))
        curves = finish.tail(m, rows, events)
        assert len(tails) == len(active) == len(curves) == 4
        for r, move, curve in zip(tails, active, curves):
            assert r["leg"] == move["leg"] == curve["leg"]
            r.update(motion_gap_ms=move["gap_ms"], half_ms=curve["half_ms"])
        row = paired_replay.cost(m, path, tails)
        assert row["exact"] == 4 and row["positive"] + row["zero"] == m["submitted"]
        image = images.get(label)
        if image:
            assert int(image["tails"]) == 4
            assert int(image["transitions"]) == sum(t["reports"] for t in tails)
            assert int(image["changed"]) + int(image["equal"]) == int(image["transitions"])
        windows = continuous.sustained(m, rows, events)
        starts = wake.judge(m, rows, events, expected_starts=5)
        turn = continuous.turn(m, rows, events)
        row.update(
            path=title,
            clean=sum(t["clean"] for t in windows),
            missing=sum(t["shortfall"] for t in windows),
            bad_steps=sum(t["bad_step"] for t in windows),
            starts=sum(t["success"] for t in starts),
            first_move_ms=median(t["move_ms"] for t in starts if t["success"]),
            first_correct=turn["first_correct"],
            reported=m["submitted"],
            skipped=checks["skipped_count"],
            coverage=measured["energy_coverage"],
            gpu_p99_us=checks.get("gpu_us_99") if image else None,
            submit_p99_us=checks.get("critical_us_99"),
            changed_images=int(image["changed"]) if image else None,
            image_gap_ms=float(image["max_change_interval_ms"]) if image else None,
            image_step_px=float(image["max_step_px"]) if image else None,
        )
        results.append(row)
    return {"results.csv": results}


def describe(results):
    print("Recorded M5 Max  ·  macOS 26.4  ·  120 Hz  ·  1531 × 961 cards")
    print("One replay per path, same 1,129 scheduled packets. No live rendering.\n")
    print("Path      Clean   Gap ms  Step px  Stop ms   CPU ms   GPU ms   End MiB   GPU mW")
    for r in results:
        gpu = f"{r['gpu_ms']:.1f}" if r["gpu_ms"] is not None else "—"
        gap, step = r["image_gap_ms"], r["image_step_px"]
        print(
            f"{r['path']:9} {r['clean']}/4 {gap if gap is not None else r['gap_ms']:8.1f} "
            f"{step if step is not None else r['step_px']:8.3f} {r['stop_ms']:8.1f} "
            f"{r['cpu_ms']:8.1f} {gpu:>8} {r['end_mib']:9.1f} {r['gpu_mw']:8.0f}"
        )
    print(
        """
Clean counts complete 800 ms contact windows. Gap and step are worst
across four stops, using hardware readbacks at recorded positions.
Stop is the slowest time from final movement input to exact rest.
* Surface has timing for a synchronized edge only. Its movement uses
  positions from the trace. Compositor GPU time is unmeasured.
CPU and GPU ms cover the entire replay. Power includes all desktop GPU
work. None of these readings measure your current machine.

A later changing-list trial coincided with a WindowServer crash.
The cause is unresolved. Avoid live tests on a work desktop.""".strip("\n")
    )


def cache_pairs(folder, handoff=False):
    """Summarize paired trial totals. The full audit also checks the raw command intervals."""
    env = json.loads((folder / "environment.json").read_text())
    trials = read_csv(folder / "trials.csv")
    arms = "SBHJ" if handoff else "ASBF"
    assert len(trials) == 32 and not env["meter_status"]
    if handoff:
        # Tapes also encode when to mutate layers. The cache outputs
        # must agree even though the event and action tapes differ.
        assert env["positions"]["S"] == env["positions"]["B"]
        assert len({env["images"][k]["sha256"] for k in "BHJ"}) == 1
        assert all(env["images"][k]["count"] == 1215 for k in arms)
    else:
        assert env["positions"]["S"] == env["positions"]["B"] == env["positions"]["F"]
        assert env["positions"]["A"] != env["positions"]["S"]
    assert [[int(r["block"]), r["arm"], int(r["phase"])] for r in trials] == env["order"]
    fields = ("cpu_ms", "gpu_ms", "gpu_mw", "end_mib", "process_mj")
    groups = {k: [] for k in arms}
    for i, r in enumerate(trials, 1):
        k = r["arm"]
        assert int(r["index"]) == i and int(r["block"]) == (i - 1) // 4 + 1
        assert k in groups and len(groups[k]) == (i - 1) // 4
        assert int(r["frames"]) == (1215 if handoff else 830 if k == "A" else 1091)
        if handoff:
            assert 0 <= int(r["past_period"]) <= 1215
            assert int(r["updates"]) == dict(S=1215, B=1215, H=995, J=982)[k]
        assert int(r["thermal"]) < 2 and 0.8 <= float(r["energy_coverage"]) <= 1.000001
        row = [float(r[key]) for key in fields]
        assert all(math.isfinite(x) and x > 0 for x in row)
        groups[k].append(row)
    assert all(len(group) == 8 for group in groups.values())
    summaries = []
    for k, group in groups.items():
        if k not in ("BJ" if handoff else "BF"):
            continue
        deltas = [[100.0 * (y - x) / x for x, y in zip(a, b)] for a, b in zip(groups["S"], group)]
        joint = sum(all(x < 0 for x in row[:4]) for row in deltas)
        changes = [median(values) for values in zip(*deltas)]
        power = median(r[2] for r in group)
        summaries.append((k, changes, joint, power))
    return env["machine"], env["source"]["KIT.sha256"], median(r[2] for r in groups["S"]), summaries


def describe_cache(root):
    machines = [cache_pairs(root / k) for k in ("m5", "m4")]
    assert machines[0][1] == machines[1][1]
    print(
        """
Offscreen Metal replay    Same 1,091 positions and request times
Each cache vs redrawing every position. Median of eight paired changes.
GPU time includes the local compositor. Power is for the whole GPU.
The last column counts pairs where CPU time, GPU time, GPU power and end MiB all fell.
The last percentage is the separate process energy estimate.

Device        Page       CPU     GPU    Power   Memory   Energy   All four""".strip("\n")
    )
    for device, _, base, summary in machines:
        for k, deltas, joint, power in summary:
            label = "Full" if k == "B" else "Narrow"
            changes = " ".join(f"{n:+6.1f}%" for n in deltas)
            print(f"{device:13} {label:6} {changes}    {joint}/8")
        print(
            f"  Median GPU mW   Redraw {base:.1f}   Full {summary[0][3]:.1f}   Narrow {summary[1][3]:.1f}"
        )
    print("These trials measure costs on the recorded devices. They have no display feedback.")


def describe_handoff(root):
    print()
    print("Offscreen Metal replay    1,215 samples on a local 120 Hz clock")
    print("Manual and handoff vs redrawing every sample. Both move the same cached page.")
    print("The handoff installs 25 animations. It saves 233 manual updates.")
    print(
        "Device        Mode          CPU     GPU    Power   Memory   Energy   All four   Over 8.33 ms"
    )
    machines = []
    for folder in ("m5", "m4"):
        device, kit, _, pairs = cache_pairs(root / folder, True)
        machines.append(kit)
        data = read_csv(root / folder / "trials.csv")

        def late(arm):
            return sum(int(r["past_period"]) for r in data if r["arm"] == arm)

        for k, changes, joint, _ in pairs:
            label = "Manual" if k == "B" else "Handoff"
            delta = " ".join(f"{n:+6.1f}%" for n in changes)
            print(f"{device:13} {label:9} {delta}     {joint}/8        {late('S')} -> {late(k)}")
    assert len(set(machines)) == 1
    print("Late totals count local completions out of 9,720. GPU power includes other clients.")
    blocked = read_csv(root / "stalls/blocked.csv")
    print("Owner paused after input, on the M5 Max. Only steps with the latest packet in hand.")
    for k, label in (("B", "Manual"), ("J", "Handoff")):
        part = [
            r
            for r in blocked
            if r["arm"] == k
            and not r["label"].endswith("-overlap")
            and int(r["received"])
            and int(r["wanted"])
        ]
        assert len(part) == 361
        moving = sum(int(r["motion"]) for r in part)
        match = sum(int(r["same_image"]) for r in part)
        print(
            f"{label:9} {moving:3}/{len(part)} moving in the requested direction, {match:3} exact images."
        )
    print("These images have no screen feedback. Input still in the queue can delay the stop.")


def describe_delivery(root):
    print("\nAll 1,129 events delivered individually    Offscreen Metal and local composition")
    print("Same 1,215 samples. On input vs full redraw, median of eight paired changes.")
    print("Device            CPU     GPU    Power   Memory   Energy    Early     Over 8.33 ms")
    kits = []
    for device in ("m5", "m4"):
        folder = root / "cost" / device
        meta = json.loads((folder / "environment.json").read_text())
        rows = read_csv(folder / "trials.csv")
        kits.append(meta["source"]["KIT.sha256"])
        assert not meta["meter_status"] and len(rows) == 32
        assert [[int(r["block"]), r["arm"], int(r["phase"])] for r in rows] == meta["order"]
        assert len({meta["images"][k]["sha256"] for k in "BJR"}) == 1
        assert all(meta["images"][k]["count"] == 1215 for k in "SBJR")
        groups = {k: [r for r in rows if r["arm"] == k] for k in "SBJR"}
        for k, group in groups.items():
            assert [int(t["block"]) for t in group] == list(range(1, 9))
            for t in group:
                assert (int(t["events"]), int(t["contacts"]), int(t["frames"])) == (1129, 796, 1215)
                assert int(t["thermal"]) < 2 and float(t["energy_coverage"]) >= 0.8
                assert int(t["updates"]) == dict(S=1215, B=1455, J=1222, R=1222)[k]
                assert 0 <= int(t["curves_before"]) <= int(t["curves"]) == (25 if k in "JR" else 0)
        a, b = groups["S"], groups["R"]
        fields = ("cpu_ms", "gpu_ms", "gpu_mw", "end_mib", "process_mj")
        deltas = [
            median(100 * (float(y[key]) - float(x[key])) / float(x[key]) for x, y in zip(a, b))
            for key in fields
        ]
        early = sum(int(t["curves_before"]) for t in b)
        late = [sum(int(t["past_period"]) for t in z) for z in (a, b)]
        changes = " ".join(f"{n:+6.1f}%" for n in deltas)
        print(f"{meta['machine']:13} {changes}   {early:3}/200    {late[0]} -> {late[1]}")
        energy = sum(float(s["gpu_mj"]) > float(r["gpu_mj"]) for s, r in zip(a, b))
        print(f"  Less whole-GPU energy in {energy}/8 blocks. Includes all GPU clients.")
    assert len(set(kits)) == 1
    print("Early counts animation flushes before their intended sample in host time.")
    stops = read_csv(root / "data/endpoints.csv")
    for k, name in (("J", "Callback"), ("R", "On input")):
        gated = [
            s
            for s in stops
            if s["arm"] == k and s["scenario"].split("-")[-1] in ("5", "10", "20", "50")
        ]
        assert len(gated) == 32
        count = sum(int(s["added"]) == 0 for s in gated)
        cost = max(float(s["exact_ms"]) for s in gated)
        print(f"{name:9} {count:2}/32 stops on schedule with 5–50 ms pauses, slowest {cost:.2f} ms.")
    print("Pauses start 1 ms before the next local sample. There is no screen feedback.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="Write a local frame viewer to a new file.")
    parser.add_argument(
        "--latest",
        action="store_true",
        help="Only the recent offscreen results and performance decisions.",
    )
    args = parser.parse_args()
    if args.latest:
        if args.html:
            parser.error("Choose --latest or --html.")
        if not __debug__:
            parser.error("Enable assertions.")
        import evidence

        evidence.latest(ROOT / "surface/arrival")
        raise SystemExit(0)
    results = reconstruct()
    describe(results["results.csv"])
    describe_cache(ROOT / "surface/replica")
    describe_handoff(ROOT / "surface/relay/paired")
    describe_delivery(ROOT / "surface/arrival")
    import evidence

    evidence.describe(ROOT / "surface/arrival")
    if args.html:
        if args.html.exists():
            parser.error("Choose a new filename for the viewer.")
        import view

        view.build([CARDS / (label + "-01.json") for label in ORDER], args.html)
        print("Wrote", args.html)
