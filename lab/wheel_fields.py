"""Measure the local view's real wheel events against reported drawable positions."""

from collections import Counter
import csv
import gzip
import json
import math
from pathlib import Path

from score import displacement, q, sha
from analyze import write_table

BEGAN, CHANGED, ENDED, CANCELLED, MAY_BEGIN = 1, 4, 8, 16, 32
LIMIT_US = 150000


def read_fields(path):
    with path.open() as f:
        raw = list(csv.DictReader(f))
    events = []
    for row in raw:
        r = {k: float(v) for k, v in row.items()}
        if not all(math.isfinite(x) for x in r.values()):
            raise ValueError("Non-finite input field")
        if events and r["delivery_us"] < events[-1]["delivery_us"]:
            raise ValueError("Unordered input deliveries")
        events.append(r)
    return events


def point_paths(events, axis):
    """Only classify observed fields. Equal branch results cannot identify a setting."""
    out = dict(
        compatible_both=0, compatible_double_only=0, compatible_integer_only=0, compatible_neither=0
    )
    for e in events:
        count = e["scroll_count"]
        multiplier = 1 + count / 100 if count >= 3 else 1.0
        app = e["app_" + axis]
        a = abs(app - e["double_" + axis] * multiplier) <= 1e-8
        b = abs(app - math.floor(e["integer_" + axis] * multiplier)) <= 1e-8
        kind = "both" if a and b else "double_only" if a else "integer_only" if b else "neither"
        out["compatible_" + kind] += 1
    return out


def fixed_fields(events, axis):
    """Count fractional or nonzero observations without inferring distance units."""
    key = "fixed_" + axis
    valid = [e for e in events if key in e]
    return dict(
        fixed_samples=len(valid),
        fixed_nonzero=sum(e[key] != 0 for e in valid),
        fixed_fractional=sum(e[key] != math.trunc(e[key]) for e in valid),
        fixed_while_point_zero=sum(e[key] != 0 and e["integer_" + axis] == 0 for e in valid),
    )


def signed_point_groups(events):
    """Compare both signs at the same count and CG magnitude. Leave missing signs empty."""
    groups = {}
    for e in events:
        if not (e["precise"] and e["continuous"] and e["has_cg"]):
            continue
        if e["scroll_count"] < 3:
            continue
        phase = "inertial" if int(e["flags"]) & 1 else "other"
        for axis in ("x", "y"):
            point = e["integer_" + axis]
            if not point or point != e["double_" + axis]:
                continue
            key = phase, axis, int(e["scroll_count"]), abs(point)
            groups.setdefault(key, ([], []))[int(point > 0)].append(e["app_" + axis])

    rows = []
    for (phase, axis, count, size), (neg, pos) in sorted(groups.items()):
        a = math.fsum(neg) / len(neg) if neg else None
        b = math.fsum(pos) / len(pos) if pos else None
        rows.append(
            dict(
                phase=phase,
                axis=axis,
                scroll_count=count,
                absolute_point=size,
                negative_count=len(neg),
                positive_count=len(pos),
                negative_app_mean=a,
                positive_app_mean=b,
                signed_sum=a + b if neg and pos else None,
            )
        )
    return rows


def field_comparison(events):
    rows = []
    for turn in ("single_or_pair", "repeated"):
        for moment in (0, 1):
            subset = [
                e
                for e in events
                if e["precise"]
                and e["continuous"]
                and e["has_cg"]
                and (turn == "repeated") == (e["scroll_count"] >= 3)
                and bool(int(e["flags"]) & 1) == bool(moment)
            ]
            if not subset:
                continue
            for axis in ("x", "y"):
                diff = [e["app_" + axis] - e["integer_" + axis] for e in subset]
                rows.append(
                    dict(
                        group=turn,
                        phase="inertial" if moment else "other",
                        axis=axis,
                        packets=len(subset),
                        nonzero=sum(bool(e["app_" + axis] or e["integer_" + axis]) for e in subset),
                        app_differs=sum(abs(d) > 1e-8 for d in diff),
                        double_differs=sum(
                            abs(e["double_" + axis] - e["integer_" + axis]) > 1e-8 for e in subset
                        ),
                        positive=sum(d > 1e-8 for d in diff),
                        negative=sum(d < -1e-8 for d in diff),
                        absolute_difference=sum(map(abs, diff)),
                        largest=max(map(abs, diff)),
                        **point_paths(subset, axis),
                        **fixed_fields(subset, axis),
                    )
                )
    return rows


def reversals(events):
    """Keep within-contact turns and catching the same coast separate."""
    contact = 0
    coast = 0
    caught = None
    active = False
    out = []
    for i, e in enumerate(events):
        flags = int(e["flags"])
        phase = int(e["phase"])
        sign = int(e["app_y"] < 0) - int(e["app_y"] > 0)  # positive in content-offset coordinates
        if not e["precise"] or phase & CANCELLED:
            contact = coast = 0
            caught = None
            active = False
            continue
        if flags & 1:
            contact = 0
            active = False
            caught = None
            if sign:
                coast = sign
            continue
        if phase & (MAY_BEGIN | BEGAN):
            if caught is None and coast:
                caught = i
            contact = 0
            active = True
        if phase & (BEGAN | CHANGED):
            if not active:
                contact = 0
                active = True
            if sign:
                if contact and contact != sign:
                    out.append((i, i, "within", sign))
                elif (
                    caught is not None
                    and sign == -coast
                    and e["delivery_us"] - events[caught]["delivery_us"] <= LIMIT_US
                ):
                    # A natural momentum end may precede contact by a long pause.
                    if events[caught]["delivery_us"] - events[caught - 1]["delivery_us"] <= LIMIT_US:
                        out.append((caught, i, "recatch", sign))
                contact = sign
                coast = 0
                caught = None
        if phase & ENDED:
            active = False
            contact = 0
            caught = None
    return out


def indexed_submissions(events, frames, epoch):
    """Associate each committed frame with a delivered event, without guessing between duplicate keys."""

    def key(e):
        return int(e["event_us"]), int(e["offset_q16"]), int(e["flags"])

    lookup = {key(e): i for i, e in enumerate(events)}
    repeats = Counter(key(e) for e in events)
    for frame in frames:
        if not frame["commit"]:
            continue
        packet = (
            round((frame["input"] - epoch) * 1e6),
            round(frame["source_offset"] * 65536) % (3072 * 65536),
            int(frame["event_flags"]),
        )
        if packet not in lookup and packet != (1, 0, 0):
            raise ValueError("Submitted packet missing from local wheel events")
        yield frame, lookup.get(packet, -1), repeats[packet] > 1


def index_reports(events, frames, epoch):
    shown = [
        ((r["actual"] - epoch) * 1e6, k, r["visual_offset"], ambiguous)
        for r, k, ambiguous in indexed_submissions(events, frames, epoch)
        if r["shown"] and r["actual"] > 0
    ]
    return sorted(shown, key=lambda row: row[0])


def coast_gaps(events, samples, epoch):
    """Classify adjacent positive reports in one precise coast. Times share the run epoch."""
    out = []
    for (a, i, prior_dup), (b, j, dup) in zip(samples, samples[1:]):
        if i < 0 or j < i or prior_dup or dup:
            continue
        if not int(a["event_flags"]) & 1 or not int(b["event_flags"]) & 1:
            continue
        if any(not int(e["flags"]) & 1 for e in events[i : j + 1]):
            continue
        if any(
            int(e.get("momentum", 0)) & (ENDED | CANCELLED) or int(e["flags"]) & 4 for e in events[i:j]
        ):
            continue
        if any(int(e.get("momentum", 0)) & BEGAN for e in events[i + 1 : j + 1]):
            continue
        start = (a["actual"] - epoch) * 1e6
        stop = (b["actual"] - epoch) * 1e6
        if stop <= start:
            continue
        # Anchor to the first subsequent target change, including packets
        # that never occupied a drawable of their own.
        k = next(
            (n for n in range(i + 1, j + 1) if events[n]["offset_q16"] != events[i]["offset_q16"]), None
        )
        arrived = events[k]["delivery_us"] if k is not None else None
        span = (stop - start) / 1000
        rest = (
            not a["settling"] and abs(displacement(a["source_offset"], a["visual_offset"])) <= 1 / 65536
        )
        if not rest:
            kind = "pending"
        elif arrived is None:
            kind = "unchanged"
        elif arrived <= start:
            kind = "already_due"
        elif arrived >= stop:
            kind = "inconsistent_time"
        else:
            kind = "new_after_rest"
        quiet = (arrived - start) / 1000 if kind == "new_after_rest" else None
        out.append(
            dict(
                from_packet=i + 1,
                to_packet=j + 1,
                change_packet=k + 1 if k is not None else None,
                kind=kind,
                gap_ms=span,
                step_px=displacement(b["visual_offset"], a["visual_offset"]),
                change_interval_ms=(arrived - events[i]["delivery_us"]) / 1000
                if k is not None
                else None,
                before_change_ms=quiet,
                after_change_ms=span - quiet if quiet is not None else None,
                previous_actual_us=start,
                actual_us=stop,
            )
        )
    return out


def turn_travel(events, frames, epoch):
    """Partition direct Y travel between adjacent positive reports, in physical pixels."""
    units = 65536
    period = 3072 * units
    samples = list(indexed_submissions(events, frames, epoch))
    displayed = [i for i, (f, k, dup) in enumerate(samples) if f["shown"] and f["actual"] > 0]
    if any(
        samples[b][0]["actual"] <= samples[a][0]["actual"] for a, b in zip(displayed, displayed[1:])
    ):
        return [], {"report_order": 1}

    known = [k for f, k, dup in samples if k >= 0 and not dup]
    if any(b < a for a, b in zip(known, known[1:])):
        return [], {"packet_order": 1}

    def location(k):
        return int(events[k]["offset_q16"])

    def travel(offsets):
        return sum(
            abs((b - a + period // 2) % period - period // 2) for a, b in zip(offsets, offsets[1:])
        )

    rejected = Counter()
    rows = []
    for left, right in zip(displayed, displayed[1:]):
        chunk = samples[left : right + 1]
        indices = [k for f, k, dup in chunk]
        a, b = indices[0], indices[-1]
        if any(dup for f, k, dup in chunk):
            rejected["ambiguous"] += 1
            continue
        if a < 0 or b == a:
            continue
        if any(j < i for i, j in zip(indices, indices[1:])):
            rejected["packet_order"] += 1
            continue
        # Keep a single direct contact. A catch or a phase boundary could
        # release residual glide distance and needs the other diagnostics.
        if int(events[a]["phase"]) not in (BEGAN, CHANGED) or any(
            int(e["phase"]) != CHANGED for e in events[a + 1 : b + 1]
        ):
            continue
        if any((not e["precise"] or e["momentum"] or int(e["flags"]) & 1) for e in events[a : b + 1]):
            continue
        if any(round(f["visual_offset"] * units) % period != location(k) for f, k, dup in chunk):
            rejected["target_mismatch"] += 1
            continue
        positions = [location(k) for k in range(a, b + 1)]
        path = travel(positions)
        if path >= period // 2 or any(
            abs(e["app_y"] * e["scale"]) >= 1536 for e in events[a + 1 : b + 1]
        ):
            rejected["wrap"] += 1
            continue
        if not path:
            continue
        sent = travel([location(k) for k in indices])
        net = travel([positions[0], positions[-1]])
        if not net <= sent <= path:
            raise ValueError("Direct travel must decrease or stay equal when subsampled")
        rows.append(
            dict(
                from_packet=a + 1,
                to_packet=b + 1,
                changes=b - a,
                submissions=right - left,
                display_ms=(chunk[-1][0]["actual"] - chunk[0][0]["actual"]) * 1000,
                input_path_px=path / units,
                submitted_path_px=sent / units,
                reported_path_px=net / units,
                before_submission_px=(path - sent) / units,
                after_submission_px=(sent - net) / units,
                mixed=int(path > net),
                returned_to_start=int(net == 0),
            )
        )
    return rows, dict(rejected)


def zero_contacts(events, shown, until_us):
    """Check the first zero-delta contact even when no reversal follows."""
    rows = []
    coast = None
    for i, e in enumerate(events):
        phase = int(e["phase"])
        if not e["precise"] or phase & CANCELLED:
            coast = None
            continue
        if int(e["flags"]) & 1:
            if int(e["momentum"]) & BEGAN:
                coast = None
            if e["app_y"]:
                coast = i
            continue
        if coast is None:
            continue
        last = events[coast]
        coast = None
        t = e["delivery_us"]
        if (
            not phase & (BEGAN | MAY_BEGIN)
            or e["app_y"]
            or e["app_x"]
            or t - last["delivery_us"] > LIMIT_US
        ):
            continue
        # A later Began can confirm an earlier MayBegin. Stop the interval
        # at actual input, cancellation, a second gesture or the trace end.
        began = i if phase & BEGAN else None
        limit = min(t + LIMIT_US, until_us)
        stop = i + 1
        for other in events[i + 1 :]:
            p = int(other["phase"])
            when = other["delivery_us"]
            if when >= limit:
                break
            if p & BEGAN and began is None:
                began = stop
            if (
                not other["precise"]
                or int(other["flags"]) & 1
                or other["app_x"]
                or other["app_y"]
                or p & (CANCELLED | ENDED | MAY_BEGIN)
                or (p & BEGAN and stop != began)
            ):
                limit = when
                break
            stop += 1
        if t >= until_us:
            continue
        old = post = back = 0.0
        ambiguous = False
        seen = 0
        first = None
        sign = 1 if last["app_y"] < 0 else -1
        for a, b in zip(shown, shown[1:]):
            actual, j, y, dup = b
            if not t <= actual < limit or j >= stop:
                continue
            if dup or a[3] or j < a[1] or a[0] == actual:
                ambiguous = True
            delta = displacement(y, a[2]) * sign
            if j < i:
                old += max(0, delta)
            else:
                seen += 1
                if first is None:
                    first = (actual - t) * 0.001
                post += max(0, delta)
                back += max(0, -delta)
        rows.append(
            dict(
                packet=i + 1,
                phase="began" if phase & BEGAN else "may_begin",
                began_packet=began + 1 if began is not None else None,
                delivery_us=int(t),
                prior_motion_ms=(t - last["delivery_us"]) * 0.001,
                window_ms=(limit - t) * 0.001,
                reports=seen,
                first_report_ms=first,
                old_queued_px=old,
                continued_px=post,
                opposite_px=back,
                ambiguous=int(ambiguous),
                observed=int(seen > 0 and not ambiguous),
            )
        )
    return rows


def ends(events, shown, until_us):
    """Account for every precise momentum end. Quiet is an observation, not an HID end type."""
    rows = []
    last = None
    for i, e in enumerate(events):
        momentum = int(e["momentum"])
        if not e["precise"] or not (int(e["flags"]) & 1) or momentum & CANCELLED:
            last = None
            continue
        if momentum & BEGAN:
            last = None
        if e["app_y"]:
            last = i
        if not momentum & ENDED:
            continue
        t = e["delivery_us"]
        next_us = events[i + 1]["delivery_us"] if i + 1 < len(events) else math.inf
        quiet = t + 250000
        end = min(quiet, until_us, next_us)
        status = "quiet" if end == quiet else "truncated" if end == until_us else "next_event"
        if last is None:
            rows.append(dict(packet=i + 1, delivery_us=int(t), status="no_vertical_motion", observed=0))
            continue
        start = events[last]["delivery_us"] - 240000
        sign = 1 if events[last]["app_y"] < 0 else -1
        # Stay in the same delivered coast. Do not charge direct travel to it.
        first = last
        while first > 0 and not int(events[first]["momentum"]) & BEGAN:
            earlier = events[first - 1]
            if (
                not int(earlier["flags"]) & 1
                or int(earlier["momentum"]) & (ENDED | CANCELLED)
                or earlier["app_y"] * sign > 0
                or earlier["delivery_us"] < start
            ):
                break
            first -= 1
        last_input = events[last]["delivery_us"]
        last = None
        hits = [(a, b) for a, b in zip(shown, shown[1:]) if start <= b[0] < end and first <= b[1] <= i]
        step = [displacement(b[2], a[2]) * sign for a, b in hits if a[1] >= first]
        gaps = [(b[0] - a[0]) * 0.001 for a, b in hits if a[1] >= first]
        ambiguous = any(a[3] or b[3] or a[1] > b[1] or a[0] == b[0] for a, b in hits)
        terminal = [b for a, b in hits if b[1] == i and b[0] >= t]
        ok = status == "quiet" and not ambiguous and bool(terminal) and bool(step)
        target = e["offset_q16"] / 65536
        residual = abs(displacement(terminal[-1][2], target)) if terminal else None
        late_moves = [
            b[0] for a, b in hits if a[1] >= first and abs(displacement(b[2], a[2])) > 1 / 65536
        ]
        rows.append(
            dict(
                packet=i + 1,
                delivery_us=int(t),
                status=status,
                observed=int(ok),
                last_input_us=int(last_input),
                steps=len(step),
                terminal_reports=len(terminal),
                max_gap_ms=max(gaps, default=None),
                max_step_px=max(map(abs, step), default=None),
                over_one=sum(abs(d) > 1 + 1 / 65536 for d in step),
                reverse=sum(d < -1 / 65536 for d in step),
                last_move_ms=(late_moves[-1] - last_input) * 0.001 if late_moves else None,
                residual_px=residual,
                exact=int(ok and residual <= 1 / 65536),
                ambiguous=int(ambiguous),
            )
        )
    # Keep field names consistent when a trace starts with an orphaned end.
    keys = dict.fromkeys(k for row in rows for k in row)
    return [{**keys, **row} for row in rows]


def correlate(events, frames, epoch, end, shown=None):
    if shown is None:
        shown = index_reports(events, frames, epoch)
    turns = []
    for first, i, kind, sign in reversals(events):
        t = events[i]["delivery_us"]
        stop = next(
            (
                j
                for j in range(i + 1, len(events))
                if int(events[j]["flags"]) & 1
                or int(events[j]["phase"]) & (BEGAN | MAY_BEGIN | CANCELLED)
                or events[j]["app_y"] * sign > 0
            ),
            len(events),
        )
        until = min(
            t + LIMIT_US,
            (end - epoch) * 1e6,
            events[stop]["delivery_us"] if stop < len(events) else math.inf,
        )
        start = events[first]["delivery_us"]
        stale = opposed = 0.0
        lag = first_step = None
        ambiguous = False
        for a, b in zip(shown, shown[1:]):
            actual, k, y, dup = b
            if not start <= actual < until:
                continue
            change = displacement(y, a[2]) * sign
            if dup or a[3]:
                ambiguous = True
            if k < first:
                stale += max(0, -change)
                continue
            if k >= stop:
                break
            if change < 0:
                opposed -= change
            if k < i or abs(change) <= 1 / 65536:
                continue
            if first_step is None:
                first_step = change
            if change > 0:
                lag = (actual - t) * 0.001
                break
        turns.append(
            dict(
                kind=kind,
                packet=i + 1,
                delivery_us=int(t),
                window_ms=(until - t) * 0.001,
                old_queued_px=stale,
                opposed_after_contact_px=opposed,
                first_step_px=first_step,
                response_ms=lag,
                ambiguous=int(ambiguous),
                observed=int(lag is not None and not ambiguous),
            )
        )
    return turns


def speed_windows(events, frames, epoch, end):
    # Direct, precise vertical travel only. End a run on any phase boundary,
    # sign change or delivery hole >100 ms. Use fixed whole 100 ms windows.
    bands = {"slow": [], "medium": [], "fast": []}
    start = None
    sign = 0
    windows = []
    for i, e in enumerate(events):
        t = e["delivery_us"]
        phase = int(e["phase"])
        direct = bool(e["precise"] and phase & (BEGAN | CHANGED) and not int(e["flags"]) & 1)
        d = -e["app_y"]
        if (
            not direct
            or phase & BEGAN
            or d * sign < 0
            or (i and t - events[i - 1]["delivery_us"] > 100000)
        ):
            start = None
            sign = 0
        if not direct:
            continue
        if d and start is None:
            start = t
            sign = 1 if d > 0 else -1
            total = 0
        while start is not None and t - start >= 100000:
            if total and start + 100000 <= (end - epoch) * 1e6:
                windows.append((start, total * 10, sign))
            start += 100000
            total = 0
        if start is not None:
            total += abs(d)
    shown = sorted(
        ((r["actual"] - epoch) * 1e6, r["visual_offset"])
        for r in frames
        if r["commit"] and r["shown"] and r["actual"] > 0
    )
    for t, speed, direction in windows:
        key = "slow" if speed < 120 else "medium" if speed < 800 else "fast"
        inside = [p for p in shown if t <= p[0] < t + 100000]
        moves = [displacement(b[1], a[1]) * direction for a, b in zip(inside, inside[1:])]
        bands[key].append(
            dict(
                start_us=t,
                points_s=speed,
                band=key,
                reports=len(inside),
                changes=sum(abs(m) > 1 / 65536 for m in moves),
                opposite=sum(m < -1 / 65536 for m in moves),
                max_abs_step_px=max(map(abs, moves), default=None),
            )
        )
    return sorted(sum(bands.values(), []), key=lambda w: w["start_us"])


def summarize(folder, meta, zipped):
    fields = folder / "fields.csv"
    if sha(fields) != meta["fields_sha256"] or sha(zipped) != meta["trace_sha256"]:
        raise ValueError("Local traces do not match the run")
    events = read_fields(fields)
    if len(events) != meta["inputs"]:
        raise ValueError("Missing local input fields")
    if not events:
        return "No wheel events in the view. No input comparison is available."
    with gzip.open(zipped, "rt") as f:
        frames = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    comparisons = field_comparison(events)
    signs = signed_point_groups(events)
    shown = index_reports(events, frames, meta["epoch"])
    turns = correlate(events, frames, meta["epoch"], meta["end"], shown)
    until_us = (meta["end"] - meta["epoch"]) * 1e6
    contacts = zero_contacts(events, shown, until_us)
    stops = ends(events, shown, until_us)
    speeds = speed_windows(events, frames, meta["epoch"], meta["end"])
    positive = sorted(
        (
            t
            for t in indexed_submissions(events, frames, meta["epoch"])
            if t[0]["shown"] and t[0]["actual"] > 0
        ),
        key=lambda t: t[0]["actual"],
    )
    gaps = coast_gaps(events, positive, meta["epoch"])
    travel, rejected = turn_travel(events, frames, meta["epoch"])
    for path, rows in (
        ("fields-summary.csv", comparisons),
        ("point-signs.csv", signs),
        ("turns.csv", turns),
        ("turn-travel.csv", travel),
        ("coast-gaps.csv", gaps),
        ("speed.csv", speeds),
        ("zero-contact.csv", contacts),
        ("momentum-end.csv", stops),
    ):
        if rows:
            write_table(folder / path, rows)
    lines = ["LOCAL INPUT   Includes warmup. Point fields come from the same wheel events as AppKit."]
    if not comparisons:
        lines.append("No comparable precise continuous CG events.")
    for r in comparisons:
        if r["axis"] == "y":
            lines.append(
                f"{r['group']} {r['phase']}   Y differed on {r['app_differs']}/{r['packets']} packets. Largest {r['largest']:.3f} pt."
            )
    if signs:
        paired = [r for r in signs if r["signed_sum"] is not None]
        uneven = sum(abs(r["signed_sum"]) > 1e-8 for r in paired)
        lines.append(
            f"Repeated input   {len(paired)}/{len(signs)} groups saw both signs, {uneven} asymmetric. See point-signs.csv."
        )
    for kind in ("within", "recatch"):
        items = [t for t in turns if t["kind"] == kind]
        ok = [t for t in items if t["observed"]]
        latency = f"{q([t['response_ms'] for t in ok], 50):.2f} ms" if ok else "n/a"
        lines.append(
            f"{kind}   {len(ok)}/{len(items)} turns observed. Median delivery to reversed report {latency}."
        )
    if gaps:
        for group in ("new_after_rest", "pending"):
            subset = [r["gap_ms"] for r in gaps if r["kind"] == group]
            if subset:
                lines.append(
                    f"Coast {group}   {len(subset)} intervals, longest {max(subset):.2f} ms. See coast-gaps.csv."
                )
    if travel:
        mixed = sum(r["mixed"] for r in travel)
        pre = sum(r["before_submission_px"] for r in travel)
        post = sum(r["after_submission_px"] for r in travel)
        lines.append(
            f"Direct travel   {mixed}/{len(travel)} moving intervals contained both directions. "
            f"{pre:.3f} px of travel absent from submissions, {post:.3f} px more absent from positive reports. "
            "See turn-travel.csv."
        )
    if rejected:
        lines.append(
            "Excluded from direct travel   " + ", ".join(f"{k} {v}" for k, v in rejected.items())
        )
    caught = [r for r in contacts if r["observed"]]
    settled = [r for r in stops if r["observed"]]
    if contacts:
        lines.append(
            f"Zero-delta starts   {len(caught)}/{len(contacts)} resolved. "
            f"{sum(r['continued_px'] > 1 / 65536 for r in caught)} continued in the old direction on a contact packet. "
            "See zero-contact.csv for MayBegin, Began and previously queued motion."
        )
    if stops:
        lines.append(
            f"Momentum ends   {len(settled)}/{len(stops)} quiet and resolved. "
            f"{sum(r['exact'] for r in settled)} exact. See momentum-end.csv."
        )
        if settled:
            lines.append(
                f"Largest end step {max(r['max_step_px'] for r in settled):.3f} px. "
                f"Largest gap {max(r['max_gap_ms'] for r in settled):.2f} ms."
            )
    lines.append(f"{len(speeds)} complete 100 ms input windows. See speed.csv when present.")
    lines.append(
        "These are the test view’s input and Metal reports. Browser motion needs its own observation."
    )
    return "\n".join(lines)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path, help="A single trial JSON file from WheelProbe.command")
    a = p.parse_args()
    print(summarize(a.run.parent, json.loads(a.run.read_text()), a.run.with_suffix(".csv.gz")))
