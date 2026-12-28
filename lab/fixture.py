#!/usr/bin/env python3
"""Independent fixed-point packets. Generated in code without user or competitor data."""

from pathlib import Path
from random import Random
import argparse


def fixture():
    out = ["delivery_us,event_us,offset_q16,flags"]
    y = 0
    rng = Random(482119)
    previous = -1

    def send(t, delta, flags):
        nonlocal y, previous
        y = (y + delta) % 3072
        delivery = max(previous + 1, t + rng.randrange(300, 1901))
        previous = delivery
        out.append(f"{delivery},{t},{65536 * y},{flags}")

    # One warmup and four measured flicks. Vary direction, quantization,
    # interval distribution, progress through the seam and end phase.
    for i, (direction, quantum, spacing) in enumerate(
        [
            (1, 2, [12] * 8 + [23] * 6 + [49] * 3),
            (-1, 2, [15] * 10 + [29] * 5 + [58] * 2),
            (1, 1, [11, 13, 10, 16, 11, 20, 13, 22, 24, 28, 23, 26, 35, 37, 41, 46, 67]),
            (1, 2, [18, 21, 20, 17, 24, 19, 23, 28, 27, 32, 31, 39, 43, 55, 75]),
            (-1, 1, [13] * 8 + [19] * 4 + [30] * 3 + [42, 63, 84]),
        ]
    ):
        t = i * 2000000 + 110000
        send(t, 0, 10)
        for d in (6, 10, 16, 22, 22, 14, 8, 4, 0):
            t += rng.randrange(9700, 20200)
            send(t, direction * d, 2)
        for d in (19, 18, 15, 13, 11, 10, 8, 7, 6, 5, 4, 4, 3, 3, 2, 2):
            t += rng.randrange(11400, 25000)
            send(t, direction * d, 3)
        for j, dt in enumerate(spacing):
            t += dt * 1000
            send(t, direction * quantum, 7 if j == len(spacing) - 1 and i % 2 else 3)
        if not i % 2:
            send(t + 14500, 0, 7)
        assert previous < (i + 1) * 2000000 - 250000
    return "\n".join(out) + "\n"


def cues(lead):
    # Shift all packets by the same amount so the earliest extra touch still
    # falls inside the measured window. The only difference between profiles
    # is notification of an unchanged position before the first delta.
    lines = fixture().splitlines()
    out = lines[:1]
    start = False
    for row in lines[1:]:
        d, e, y, flags = map(int, row.split(","))
        d += 180000
        e += 180000
        if flags & 8:
            if lead is None:
                start = True
                continue
            if lead > 0:
                out.append(f"{d - lead * 1000},{e - lead * 1000},{y},2")
        if start:
            flags |= 8
            start = False
        out.append(f"{d},{e},{y},{flags}")
    return "\n".join(out) + "\n"


CUES = {"bare": None, "contact": 0, "cue16": 16, "cue33": 33, "cue67": 67, "cue150": 150}


def files():
    out = {"mixed.csv": fixture(), "continuous.csv": long_flicks()}
    out.update({k + ".csv": cues(v) for k, v in CUES.items()})
    return out


def long_flicks():
    """Synthetic constant contact followed by a quantized exponential deceleration."""
    from math import expm1

    rng = Random(783684)
    out = ["delivery_us,event_us,offset_q16,flags"]
    position = 0
    previous = -1

    def send(when, delta, flag):
        nonlocal previous, position
        assert when > previous
        position = (position + delta) % 3072
        delivery = when + rng.randrange(250, 1601)
        out.append(f"{delivery},{when},{position * 65536},{flag}")
        previous = when

    # Keep warmup independent of the scored starts. Alternate delivery
    # rates, signs, contact warning and quantization. The short positive
    # stroke is caught in progress by a negative direct gesture.
    for first, rate, delta, lead, distance, quantum, interrupt in [
        (100000, 120, 6, 24000, 108, 2, False),
        (2400000, 120, 10, 0, 216, 2, False),
        (5450000, 240, 4, 33500, 192, 1, False),
        (8500000, 120, 8, 14500, 168, 2, True),
        (9275000, 120, -6, 0, 132, 2, False),
        (12325000, 240, -7, 46300, 294, 1, False),
    ]:
        if lead:
            send(first - lead, 0, 10)
        count = 42 if interrupt else (rate if first > 2_000_000 else 30)
        for j in range(count):
            send(first + round(1e6 * j / rate), delta, 10 if not (lead or j) else 2)
        last = first + round(1e6 * (count - 1) / rate)
        tau = distance / (rate * abs(delta))
        consumed = 0
        for j in range(1, 241):
            when = last + round(j * 1e6 / 120)
            if interrupt and when >= 9_272_000:
                break
            # Round cumulative travel to whole input quanta. Delay nothing
            # beyond the last rounded movement and send no synthetic zeros.
            offset = quantum * round(-distance * expm1(-j / (120 * tau)) / quantum)
            if offset > consumed:
                direction = 1 if delta > 0 else -1
                send(when, direction * (offset - consumed), 7 if offset == distance else 3)
                consumed = offset
                if consumed == distance:
                    break
        assert (consumed == distance) != interrupt
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for name, text in files().items():
        path = Path(__file__).with_name("fixtures") / name
        if args.check:
            if path.read_text() != text:
                raise SystemExit(f"Fixture {name} differs from generator.")
        else:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
