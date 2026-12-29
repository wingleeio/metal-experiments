"""Summarize whole-replay costs without mixing captures, edge feedback or different inputs."""

import csv
import gzip
from statistics import median

from analyze import positive, quantile, write_table
from score import sha


def schedule(labels, rounds):
    # Capture belongs to the first block only. Reverse every other block
    # so that the same path is not always measured on the hotter machine.
    paths = [key for key in labels if key != "capture"]
    orders = [list(reversed(paths)) if i % 2 else paths.copy() for i in range(rounds)]
    if "capture" in labels:
        orders[0].insert(0, "capture")
    return orders


def active(m, frames, events, recover=None):
    from gesture import windows

    if recover is None:

        def recover(y):
            q = y * 65536
            if abs(q % 1 - 0.5) <= 0.501e-9 * 65536:
                return None
            return int(q + 0.5) % (3072 * 65536)

    shown = positive([r for r in frames if r["measured"] and r["commit"]])
    for i, (start, end, _, dest) in enumerate(windows(events), 1):
        indexes = [
            j
            for j, t in enumerate(shown)
            if start <= (t["sampled"] - m["epoch"]) * 1e6 < end and int(t["event_flags"]) & 1
        ]
        result = dict(
            trial=m["trial"],
            label=m["label"],
            leg=i,
            reports=len(indexes),
            changed=0,
            after_motion=0,
            gap_ms=None,
            endpoint=0,
        )
        if indexes and indexes[0] > 0:
            seq = [shown[indexes[0] - 1]] + [shown[j] for j in indexes]
            if any(recover(t["visual_offset"]) is None for t in seq):
                yield result
                continue
            last = seq[0]
            for idx, t in enumerate(seq[1:], 1):
                if recover(last["visual_offset"]) != recover(t["visual_offset"]):
                    dt = 1000 * (t["actual"] - last["actual"])
                    assert dt > 0
                    result["gap_ms"] = max(result["gap_ms"] or 0, dt)
                    result["changed"] += 1
                    result["after_motion"] = len(seq) - idx - 1
                    last = t
            result["endpoint"] = int(recover(seq[-1]["visual_offset"]) == recover(dest))
        yield result


def cost(meta, path, tails):
    if sha(path) != meta["trace_sha256"]:
        raise ValueError("Trace changed after collection.")
    with gzip.open(path, "rt") as stream:
        rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(stream)]
    calls = [r for r in rows if r["measured"] and r["commit"]]
    shown = positive(calls)
    direct = [r for r in shown if int(r["event_flags"]) & 3 == 2]
    if len(calls) != meta["submitted"] or len(shown) != meta["positive"]:
        raise ValueError("Replay accounting mismatch.")
    edge = bool(meta.get("edge_width"))
    seconds = meta["end"] - meta["start"]
    cpu_ms = meta["cpu_pct"] * 10 * seconds
    gpu_ms = None
    if calls and not edge and all(0 < f["gpu_start"] <= f["gpu_end"] for f in calls):
        gpu_ms = 1000 * sum(f["gpu_end"] - f["gpu_start"] for f in calls)
    mw = meta.get("power", {}).get("gpu_mw")
    age = [(r["actual"] - r["input"]) * 1000 for r in direct]
    complete = tails and all(int(t["exact"]) for t in tails)

    def worst(key):
        if complete and all(t[key] != "" for t in tails):
            return max(float(t[key]) for t in tails)

    return dict(
        trial=meta["trial"],
        label=meta["label"],
        iteration=meta["iteration"],
        feedback="edge" if edge else "viewport",
        seconds=seconds,
        positive=len(shown),
        zero=meta["zero"],
        unknown=meta["unknown"],
        direct=len(direct),
        direct_p95_ms=quantile(age, 0.95) if age else None,
        tails=len(tails),
        exact=sum(int(t["exact"]) for t in tails),
        gap_ms=worst("motion_gap_ms"),
        report_gap_ms=worst("max_gap_ms"),
        step_px=worst("max_step_px"),
        half_ms=worst("half_ms"),
        stop_ms=worst("settle_ms"),
        cpu_ms=cpu_ms,
        gpu_ms=gpu_ms,
        end_mib=meta["phys_end"] / 2**20,
        peak_mib=meta["peak_bytes"] / 2**20,
        app_mj=meta["process_energy_nj"] * 1e-6 if meta.get("process_energy_nj") else None,
        gpu_mw=mw,
        gpu_mj=mw * seconds if mw is not None else None,
    )


def compare(folder, records, motion):
    digest = sha(motion)
    tails = []
    if (folder / "tails.csv").exists():
        with (folder / "tails.csv").open() as stream:
            tails = list(csv.DictReader(stream))
    rows = []
    for m, path in records:
        if m["label"] == "capture":
            continue
        if m["motion_sha256"] != digest or m["exit_status"]:
            raise ValueError("The comparison requires complete runs of one recording.")
        group = [t for t in tails if t["trial"] == m["trial"]]
        rows.append(cost(m, path, group))
    write_table(folder / "replays.csv", rows)
    labels = {r["label"] for r in rows}
    pages = labels in ({"page", "bands"}, {"page", "center"}) and all(
        r["feedback"] == "edge" for r in rows
    )
    baseline = (
        "page"
        if pages
        else "worker"
        if labels == {"worker", "step"}
        else "linear"
        if "colors" in labels
        else "extended"
        if "extended" in labels and "glide" not in labels
        else "glide"
    )
    filename = f"vs-{baseline}.csv"
    ref = {r["iteration"]: r for r in rows if r["label"] == baseline}
    lines = [
        "SAME INPUT    Median of each path's complete replay totals",
        "Path       Stops   Gap ms  Step px  Age ms   CPU ms   GPU ms   End MiB  GPU mW  Zero",
    ]
    stats = []
    for label in dict.fromkeys(r["label"] for r in rows):
        group = [r for r in rows if r["label"] == label]
        edge = group[0]["feedback"] == "edge"

        def show(field, precision=1):
            values = [t[field] for t in group]
            if any(x is None for x in values):
                return "—"
            return f"{median(values):.{precision}f}"

        endpoints = f"{sum(r['exact'] for r in group)}/{sum(r['tails'] for r in group)}"
        title = label + ("*" if edge else "")
        lines.append(
            f"{title:10} {endpoints:>5} {show('gap_ms'):>8} {show('step_px', 3):>8}"
            f" {show('direct_p95_ms'):>7} {show('cpu_ms'):>8} {show('gpu_ms'):>8}"
            f" {show('end_mib'):>9} {show('gpu_mw', 0):>7} {sum(r['zero'] for r in group):>5}"
        )
        if (edge and not pages) or label == baseline:
            continue
        for field in (
            "cpu_ms",
            "gpu_ms",
            "end_mib",
            "peak_mib",
            "app_mj",
            "gpu_mw",
            "gpu_mj",
            "direct_p95_ms",
            "gap_ms",
            "step_px",
            "half_ms",
            "stop_ms",
            "positive",
            "direct",
            "zero",
        ):
            pairs = [(ref[r["iteration"]][field], r[field]) for r in group]
            if any(a is None or b is None for a, b in pairs):
                continue
            stats.append(
                dict(
                    reference=baseline,
                    label=label,
                    metric=field,
                    pairs=len(pairs),
                    lower=sum(b < a for a, b in pairs),
                    higher=sum(b > a for a, b in pairs),
                    median_difference=median(b - a for a, b in pairs),
                    median_change_pct=median(100 * (b - a) / a for a, b in pairs)
                    if all(a > 0 for a, b in pairs)
                    else None,
                )
            )
    if stats:
        write_table(folder / filename, stats)
    lines.extend(
        [
            "Stops and zero-time submissions are totals. Gap and step are worst per replay.",
            "Gap runs between changed positions. Repeated colors after the stop are excluded from this measure.",
            "Age is P95 direct input age. GPU ms is app command time. GPU mW includes the whole desktop.",
            "No scored stop or an incomplete stop leaves the gap and step blank. Check the recordings below.",
        ]
    )
    if pages:
        lines.append(
            "* The paired page comparison uses left-column timing in both paths. Compositor GPU time is unavailable."
        )
    elif any(r["feedback"] == "edge" for r in rows):
        lines.append(f"* Only the left column has timing feedback. It is excluded from {filename}.")
    if len(ref) > 1:
        lines.append(f"Counts for each cost and relative changes appear in {filename}.")
    else:
        lines.append("One launch per path. Use --rounds 4 to repeat with reversed order.")
    lines.append("")
    return lines
