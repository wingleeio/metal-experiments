"""Recover the image available under a strict one-interval lease.

A consumer copies or retains the last accepted image. A late texture cannot
replace it after its lease expires. This is a deadline reconstruction, not
a display measurement. Completion timestamps come from the recorded GPU.
"""

from itertools import groupby
import csv, gzip, json, math
from statistics import median


def inputs(tape):
    events = [v for v in tape if v[0]]
    dates = {t: (event, q) for op, t, index, event, q, *_ in tape if not op and index}
    last = 1742  # Same endpoint as lab/playout. Later warm ticks contain no input.
    assert max(dates) <= last <= max(v[1] for v in tape if not v[0])
    sections = []
    for moving, values in groupby(events, lambda v: bool(v[5] & 1)):
        if moving:
            rows = list(values)
            # Momentum starts at the first opportunity after receipt. Keep
            # source time separately for measuring input-to-end latency.
            end = rows[-1][2]
            ceil = lambda t: (t + 999999) // 1000000
            sections.append(
                (ceil(rows[0][1]), ceil(events[end][1]) if end < len(events) else last + 1, rows[-1])
            )
    assert len(sections) == 6 and len(dates) == 1215
    return dates, sections, last


def positions(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    points = {}
    for r in rows:
        q = int(r["q16"])
        y = (q >> 16) + int(r["numerator"]) / int(r["denominator"])
        assert abs(y - q / 65536) < 0.004
        v = (y, r["sha256"])
        assert points.setdefault(q, v) == v
    return points


def costs(key, record, submitted, dates, parts):
    # Classify by intended final identity. A superseded offer includes the
    # cost even if its original lease could not be shortened.
    latest = {(t, n, q) for t, (n, q) in dates.items()}
    momentum = set()
    for start, stop, _ in parts:
        momentum.update(t for t in dates if start <= t < stop)
    assert len(momentum) == 659

    def category(w):
        if (w["tick"], w["packet"], w["q"]) not in latest:
            return "superseded"
        return "momentum" if w["tick"] in momentum else "contact"

    charged = 0
    for name in ("contact", "superseded", "momentum"):
        chosen = [w for w in submitted if category(w) == name]
        gpu = [(w["gpuEnd"] - w["gpuStart"]) * 1e6 for w in chosen]
        charged += sum(gpu)
        queue = [max(w["gpuStart"] - w["submitted"], 0) * 1e6 for w in chosen]
        p99 = lambda xs: round(sorted(xs)[math.ceil(0.99 * len(xs)) - 1], 6) if xs else ""
        yield dict(
            **key,
            part=name,
            writes=len(chosen),
            gpu_ms=round(sum(gpu) * 0.001, 6),
            median_us=round(median(gpu), 6) if gpu else "",
            p99_us=p99(gpu),
            queue_p99_us=p99(queue),
            over_500us=sum(x > 500 for x in gpu),
            over_1000us=sum(x > 1000 for x in gpu),
            long_gpu_ms=round(sum(x for x in gpu if x > 500) * 0.001, 6),
        )
    assert abs(charged * 1e-3 - record["gpu_ms"]) < 0.00001


def one(folder, record, poses, spec, read, ends, sections, breakdown):
    key = {k: record[k] for k in ("scenario", "block", "arm")}
    group, b, k = key.values()
    dates, parts, last = spec
    stream = gzip.decompress((folder / f"{group}-{b}-{k}.log.gz").read_bytes()).decode()
    meta, raw = stream.split("\n", 1)
    meta = json.loads(meta)
    writes = read(raw.split("CALLBACKS\n")[0])
    submitted = [w for w in writes if w["submitted"]]
    breakdown.extend(costs(key, record, submitted, dates, parts))
    assert poses[submitted[-1]["q"]][1] == meta["final"]
    by_image = {(w["tick"], w["packet"], w["q"]): w for w in writes}
    target, shown = {}, {}
    t0 = meta["zero"]
    intended = available = None
    misses = 0
    for t in range(min(dates), last + 1):
        if t in dates:
            event, intended = dates[t]
            w = by_image[(t, event, intended)]
            ready = max(w["submitted"], w["gpuEnd"])
            if ready and ready <= t0 + t * (1 / 120) + 1 / 120:
                available = intended
            else:
                misses += 1
        target[t], shown[t] = intended, available
    assert misses == record["missed"]

    def different(u, v):
        return poses[u][1] != poses[v][1]

    def speed(seq, t):
        y = poses[seq[t]][0] - poses[seq[t - 1]][0]
        return (y + 1536) % 3072 - 1536

    def changes(seq, t):
        return different(seq[t - 1], seq[t])

    def peak(seq, ts):
        return max(abs(speed(seq, t) - speed(seq, t - 1)) for t in ts)

    for i, (start, end, closing) in enumerate(parts, 1):
        assert None not in (shown[t] for t in range(start - 2, end))
        ts = range(start, end)
        moves = [t for t in ts if changes(target, t)]
        lost = [t for t in moves if not changes(shown, t)]
        sections.append(
            dict(
                **key,
                section=i,
                ideal=len(moves),
                held=len(lost),
                wrong=sum(different(target[t], shown[t]) for t in ts),
                ideal_peak=round(peak(target, ts), 6),
                peak=round(peak(shown, ts), 6),
            )
        )
        _, _, packet, stamp, q, flags, *_ = closing
        if not flags & 4:
            continue
        date = next(t for t in ts if dates.get(t) == (packet, q))
        w = by_image[date, packet, q]
        ready = max(w["submitted"], w["gpuEnd"])
        terminal = range(max(start, date - 29), date + 1)
        ends.append(
            dict(
                **key,
                section=i,
                packet=packet,
                card=int(packet != 69),
                tick=date,
                exact_ms=round(1e3 * (ready - t0 - stamp / 1e6), 6) if ready else "",
                miss=int(not ready or ready > t0 + date * (1 / 120) + 1 / 120),
                held_250=sum(t in lost for t in terminal),
                wrong_250=sum(different(target[t], shown[t]) for t in terminal),
                last_step=round(abs(speed(shown, date)), 6),
                largest_step_250=round(max(abs(speed(shown, t)) for t in terminal), 6),
            )
        )


def reconstruct(folder, records, arms, tapes, write, output, read):
    points = {k: positions(folder / (k + ".csv")) for k in arms}
    specs = {name: inputs(tape) for name, tape in tapes.items()}
    sections, ends, motion, breakdown = [], [], [], []
    for record in records:
        one(
            folder,
            record,
            points[record["arm"]],
            specs[record["scenario"]],
            read,
            ends,
            sections,
            breakdown,
        )
    assert len(ends) == 5 * len(records) and len(sections) == 6 * len(records)
    for g in ("normal", "stall"):
        for k in arms:
            pick = lambda rows: [r for r in rows if r["scenario"] == g and r["arm"] == k]
            legs, closing = pick(sections), pick(ends)
            cards = [r for r in closing if r["card"]]
            available = [r["exact_ms"] for r in cards if r["exact_ms"] != ""]
            n = 8 if g == "normal" else 4
            assert len(cards) == 4 * n and sum(r["ideal"] for r in legs) == 657 * n
            motion.append(
                dict(
                    scenario=g,
                    arm=k,
                    changes=657 * n,
                    held=sum(r["held"] for r in legs),
                    wrong=sum(r["wrong"] for r in legs),
                    ideal_peak=max(r["ideal_peak"] for r in legs),
                    peak=max(r["peak"] for r in legs),
                    ends=len(closing),
                    late=sum(r["miss"] for r in closing),
                    held_250=sum(r["held_250"] for r in closing),
                    wrong_250=sum(r["wrong_250"] for r in closing),
                    worst_step_250=max(r["largest_step_250"] for r in closing),
                    card_misses=sum(r["miss"] for r in cards),
                    card_incomplete=len(cards) - len(available),
                    card_max_ms=max(available) if available else "",
                )
            )
    for name, rows in (
        ("parts", breakdown),
        ("ends", ends),
        ("sections", sections),
        ("motion", motion),
    ):
        output(folder / (name + ".csv"), rows, write)
