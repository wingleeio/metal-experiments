"""Independently integrate the coast and classify lost reports by requested motion."""

import math

PERIOD = 3072
Q = 65536


def delta(y, x):
    return (y - x + PERIOD / 2) % PERIOD - PERIOD / 2


def remaining(fraction):
    # Area still to travel under the piecewise-linear velocity profile.
    x = min(1.0, max(0.0, fraction))
    return 2 * (1 - x) ** 2 if x >= 0.5 else 1 - 2 * x**2


def check(rows, hz, driver):
    # Replay only inputs that the renderer actually sampled, in submission
    # order. Events that arrive between those samples are never looked up.
    # Integrate the age of each individual displacement. No shared epoch or
    # simulation of the C implementation's internal timestamp accumulator.
    step = 1 / hz
    pending = []
    last = None
    previous_event = previous_source = direction = position = 0
    max_error = 0
    for r in rows:
        source, event = r["source_offset"], r["input"]
        sample = r["sampled"] if driver == "demand" else r["target"]
        elapsed = sample - last if last is not None else 0.0
        momentum = int(r["event_flags"]) & 1
        increment = delta(source, previous_source)
        interval = event - previous_event
        reset = (
            last is None
            or not momentum
            or interval < 0
            or not 0 <= elapsed <= 0.18
            or abs(increment) > 8
            or abs(increment) > 540 * max(interval, 0.5 * step)
            or increment * direction < 0
            or len(pending) >= 16
        )
        if reset:
            pending = []
            position = source
        else:
            advance = step if driver == "demand" else min(step, elapsed)
            pending = [(age + advance, duration, dx) for age, duration, dx in pending]
            if increment:
                pending.append((step, max(1 / 30, min(1 / 15, interval * 2)), increment))
            pending = [p for p in pending if remaining(p[0] / p[1]) >= 1e-5]
            unspent = sum(dx * remaining(age / duration) for age, duration, dx in pending)
            gap = delta(source, position)
            residual = math.copysign(min(abs(gap), 3.5, abs(unspent)), gap)
            position = (source - residual) % PERIOD
        err = abs(delta(position, r["visual_offset"]))
        max_error = max(max_error, err)
        # Timestamps were serialized to ns resolution. Allow one Q16 unit.
        if err > 1 / Q or bool(pending) != bool(r["settling"]):
            raise ValueError(f"Incorrect trajectory at frame {int(r['i'])}, deviation {err:.7f} px")
        if reset or increment:
            previous_event = event
        if increment:
            direction = increment
        if not momentum:
            direction = 0.0
        previous_source, last = source, sample
    return max_error


def classify(m, trace, driver):
    layer = driver == "layer"
    checks = [r for r in trace if r["commit"] or (layer and r["sampled"])]
    if any(r["input"] - r["sampled"] > 0.0000015 for r in checks):
        raise ValueError("A packet was dated after its sample.")
    err = check(checks, m["hz"], driver)
    row = dict(trial=m["trial"], label=m["label"], checked=len(checks), error_q16=err * Q)
    if layer:
        return row
    counts = {
        k: 0
        for k in ("unchanged", "changed", "unanchored", "begin", "other_direct", "momentum", "other")
    }
    previous = None
    for r in checks:
        y = int(r["visual_offset"] * Q + 0.5) % (PERIOD * Q)
        if r["actual"] > 0:
            previous = y
        elif r["measured"] and r["shown"]:
            flags = int(r["event_flags"])
            counts[
                "unanchored" if previous is None else "unchanged" if y == previous else "changed"
            ] += 1
            counts[
                "momentum"
                if flags & 1
                else "begin"
                if flags & 8
                else "other_direct"
                if flags & 2
                else "other"
            ] += 1
    assert counts["unchanged"] + counts["changed"] + counts["unanchored"] == m["zero"]
    assert counts["begin"] + counts["other_direct"] + counts["momentum"] + counts["other"] == m["zero"]
    return dict(**row, **{"zero_" + k: v for k, v in counts.items()})
