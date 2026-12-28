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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = Path(__file__).with_name("fixtures") / "mixed.csv"
    if args.check:
        if path.read_text() != fixture():
            raise SystemExit("Fixture differs from generator.")
    else:
        path.parent.mkdir(exist_ok=True)
        path.write_text(fixture())
