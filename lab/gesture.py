"""Compare local gesture replays using the recorded packets as the common reference."""

import csv
import gzip
from pathlib import Path
from score import displacement, sha
from analyze import positive, write_table


def packets(path):
    if path.stat().st_size > 65536 * 64 + 100:
        raise ValueError("Motion file exceeds the input limit.")
    with path.open() as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["delivery_us", "event_us", "offset_q16", "flags"]:
            raise ValueError("Select a motion.csv from a previous recording.")
        values = []
        for r in reader:
            if len(r) != 4 or not all(
                v and v.isascii() and v.isdigit() and len(v) <= 10 for v in r.values()
            ):
                raise ValueError("Malformed motion packet.")
            t, e, y, flags = [int(v) for v in r.values()]
            if (
                len(values) >= 65536
                or e < 1
                or e > t + 1000
                or t > 630000000
                or y >= 3072 * 65536
                or flags > 15
                or (values and t < values[-1][0])
            ):
                raise ValueError("Out-of-range motion packet or unordered deliveries.")
            values.append((t, e, y, flags))
    if not values:
        raise ValueError("No motion recorded. Flick over the benchmark window after warmup.")
    return values


def windows(events):
    # Only credit explicit inertial endings. Ignore an incomplete gesture,
    # a finger interruption, or a zero-only tail when grading the endpoint.
    start = None
    for i, (_, _, _, flags) in enumerate(events):
        if not (flags & 1):
            start = None
            continue
        if start is None:
            start = i
        if not (flags & 4):
            continue
        moved = [j for j in range(start, i + 1) if j and events[j][2] != events[j - 1][2]]
        if len(moved) >= 2:
            last = moved[-1]
            t0 = max(events[start][0], events[last][0] - 250000)
            t1 = events[i + 1][0] if i + 1 < len(events) else events[i][0] + 500000
            if t0 >= 2000000 and t1 - events[last][0] >= 150000:
                yield t0, t1, events[last][1], events[i][2] / 65536.0
        start = None


def trial(meta, trace, events):
    if meta["inputs"] != len(events):
        raise ValueError("Incomplete packet replay")
    epoch = meta["epoch"]
    expected = {(e, y, flags) for _, e, y, flags in events}
    submits = [r for r in trace if r["commit"]]
    observed = {
        (
            round((r["input"] - epoch) * 1e6),
            round(r["source_offset"] * 65536) % (3072 * 65536),
            int(r["event_flags"]),
        )
        for r in submits
        if r["input"] - epoch > 0.0000015 or r["event_flags"]
    }
    if observed - expected:
        raise ValueError("A renderer read a packet that is absent from the recording.")
    rows = []
    for leg, (t0, t1, last, dest) in enumerate(windows(events), 1):
        # Restrict by the sampled packet's own time. An app can sample
        # several milliseconds after a callback obstruction.
        ts = [
            r
            for r in submits
            if r["measured"] and int(r["event_flags"]) & 1 and t0 <= (r["sampled"] - epoch) * 1e6 < t1
        ]
        shown = positive(ts)
        if shown:
            before = [r for r in positive(submits) if r["i"] < shown[0]["i"]]
            seq = before[-1:] + shown
        else:
            seq = []
        pairs = list(zip(seq, seq[1:]))
        steps = [abs(displacement(b["visual_offset"], a["visual_offset"])) for a, b in pairs]
        gaps = [(b["actual"] - a["actual"]) * 1000 for a, b in pairs]
        matching = [
            r
            for r in shown
            if round((r["input"] - epoch) * 1e6) >= last
            and abs(displacement(dest, r["visual_offset"])) < 1 / 65536
            and not r["settling"]
        ]
        exact = bool(matching and matching[-1] is shown[-1] and (int(shown[-1]["event_flags"]) & 4))
        rows.append(
            dict(
                trial=meta["trial"],
                label=meta["label"],
                leg=leg,
                tail_start_us=t0,
                last_move_us=last,
                reports=len(shown),
                zero=sum(r["shown"] and r["actual"] == 0 for r in ts),
                unknown=sum(not r["shown"] for r in ts),
                max_step_px=max(steps, default=None),
                max_gap_ms=max(gaps, default=None),
                exact=int(exact),
                settle_ms=1000 * (matching[0]["actual"] - epoch - last / 1e6) if exact else None,
            )
        )
    return len(observed), rows


def compare(folder, records, source):
    events = packets(source)
    digest = sha(source)
    lines = [
        f"All replays use the same {len(events)} local packets.",
        "Each slow tail starts at most 250 ms before its last movement. Only complete, uninterrupted momentum endings after warmup are graded.",
    ]
    rows = []
    for meta, zipped in records:
        if meta["label"] not in (
            "raw",
            "glide",
            "floor",
            "worker",
            "map",
            "extended",
            "surface",
            "linear",
            "colors",
        ):
            continue
        if meta["motion_sha256"] != digest:
            raise ValueError("Motion changed during the comparison.")
        with gzip.open(zipped, "rt") as f:
            trace = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
        sampled, group = trial(meta, trace, events)
        from finish import tail

        profile = tail(meta, trace, events)
        from paired_replay import active

        for item, curve, move in zip(group, profile, active(meta, trace, events)):
            item["motion_gap_ms"] = move["gap_ms"]
            item["after_motion"] = move["after_motion"]
            item["variation_per_px"] = curve["variation_per_px"]
            item["half_ms"] = curve["half_ms"]
            item["interrupted_intervals"] = curve["interrupted_intervals"]
        rows.extend(group)
        note = " (edge feedback)" if meta.get("edge_width") else ""
        lines.append(
            f"{meta['label'].upper()}{note}   Distinct sampled packets {sampled}/{len(events)}"
        )
        if group:
            lines.append(
                f"Exact stops {sum(r['exact'] for r in group)}/{len(group)}    Positive tail reports {sum(r['reports'] for r in group)}    Zero reports {sum(r['zero'] for r in group)}"
            )
            for k, desc, unit in (
                ("max_step_px", "Largest visible step", "px"),
                ("motion_gap_ms", "Longest gap between changed positions", "ms"),
                ("max_gap_ms", "Longest report gap including position holds", "ms"),
                ("half_ms", "Longest time to stay within half a pixel", "ms"),
                ("settle_ms", "Longest time from final motion to rest", "ms"),
            ):
                data = [r[k] for r in group if r[k] is not None]
                if data:
                    lines.append(f"{desc} {max(data):.2f} {unit}")
    if rows:
        write_table(Path(folder) / "tails.csv", rows)
    else:
        lines.append(
            "No complete coast qualified. Lift your fingers and allow time to stop. Partial gestures remain in the trace."
        )
    return lines
