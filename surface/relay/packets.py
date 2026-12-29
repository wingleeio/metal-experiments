"""Recover independent application input and compositor samples on one nominal clock."""

from __future__ import annotations
import csv
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HZ = 120
ONE = 65536
CYCLE = 3072 * ONE
GAPS = (0, 5, 10, 20, 50)
FIXTURES = ("continuous", "mixed")


def script(name):
    if name == "interrupt":
        # Each packet before a direct input would still be in flight.
        # Include replacements that cross the seam in either direction.
        raw = []
        for i in range(8):
            a = 1 if i % 2 == 0 else -1
            origin = -a * (1 if i < 4 else 2) * ONE // 2
            begin = 300000 * i + 12000
            end = begin + 100000
            touch = end + (3 if i < 4 else 7) * 8300
            raw += [
                (begin, begin, origin % CYCLE, 10),
                (end, end, (origin + 2 * a * ONE) % CYCLE, 7 if i < 4 else 3),
                (touch, touch, (origin - a * 7 * ONE) % CYCLE, 10),
            ]
        return raw
    assert name in FIXTURES
    with (ROOT / "lab/fixtures" / (name + ".csv")).open() as f:
        reader = csv.reader(f)
        assert next(reader) == ["delivery_us", "event_us", "offset_q16", "flags"]
        rows = [tuple(map(int, r)) for r in reader]
    assert all(a[0] <= b[0] for a, b in zip(rows, rows[1:]))
    return rows


def grid(name, delay=0, phase=0, overlap=False):
    events = script(name)
    assert 0 <= phase <= 8333 and delay in GAPS
    j = 0
    starts = []
    for tick in range((events[-1][0] + 350000) * HZ // 1000000 + 1):
        now = tick * 1000000 + phase * HZ
        while j < len(events) and events[j][0] * HZ <= now:
            j += 1
            _, t, q, f = events[j - 1]
            if delay and j >= 2 and f & 1 and (t - events[j - 2][1] >= 40000 or f & 4):
                # The gate withholds owner updates one millisecond before
                # a sample. The input is left queued until the gate opens.
                starts.append(now + (0 if overlap else 1000000) - 1000 * HZ)
        if j:
            pause = any(begin <= now < begin + delay * 1000 * HZ for begin in starts[-2:])
            yield tick, j, t, q, f, int(pause)


def call(grids):
    buf = "".join(f"{n} " + " ".join(map(str, u)) + "\n" for n, z in enumerate(grids, 1) for u in z)
    with TemporaryDirectory() as d:
        binary = Path(d) / "relay"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O3",
                "-Isrc",
                "surface/relay/replay.c",
                "-lm",
                "-o",
                binary,
            ],
            cwd=ROOT,
            check=True,
        )
        lines = subprocess.check_output([binary], input=buf, text=True).splitlines()
    assert len(lines) == sum(map(len, grids))
    return iter(lines)


def scenarios():
    for name in FIXTURES:
        for delay in GAPS:
            yield f"{name}-{delay}", list(grid(name, delay))
        yield name + "-overlap", list(grid(name, 50, overlap=True))
    yield "interrupt", list(grid("interrupt"))


def evaluate(sources):
    lines = call([v for _, v in sources])
    data = {}
    for label, inputs in sources:
        samples = data[label] = []
        for row in inputs:
            tick, idx, event, q, flags, pause = row
            ref, left, *both = map(int, next(lines).split())
            assert len(both) == 10
            frames = dict(tick=tick, idx=idx, packet=row, reference=ref, pending=left, blocked=pause)
            for k, values in zip("BH", (both[:5], both[5:])):
                pose, more, keys, seen, age = values
                assert 0 <= pose < CYCLE and 0 < seen <= idx and 0 <= keys <= 26
                assert not keys or not pause
                if not pause:
                    assert seen == idx
                    if not flags & 1:
                        assert pose == q and not more
                if label.endswith("-0") or label == "interrupt":
                    assert pose == ref and bool(more) == bool(left), (
                        label,
                        k,
                        row,
                        pose,
                        ref,
                        left,
                        more,
                        age,
                    )
                frames[k] = dict(q=pose, more=more, keys=keys, seen=seen, age=age)
            samples.append(frames)
        assert all(not samples[-1][k]["more"] for k in "BH")
        assert samples[-1]["B"]["q"] == samples[-1]["H"]["q"] == inputs[-1][3]
    assert next(lines, None) is None
    return data


def active(samples):
    return [
        r
        for i, r in enumerate(samples)
        if r["blocked"]
        or r["pending"]
        or (i > 0 and samples[i - 1]["pending"])
        or any(r[k]["keys"] or (i > 0 and samples[i - 1][k]["more"]) for k in "BH")
    ]


def selected(sources=None):
    return evaluate(list(scenarios()) if sources is None else sources)


def tape(samples, k):
    first = samples[0]["tick"]
    return (
        (samples[-1]["tick"] - first + 6) / HZ,
        [(r["tick"], r[k]["q"], r["packet"][1:], min(2, r[k]["keys"])) for r in samples],
    )


def encode(tape):
    dt, stream = tape
    start = stream[0][0]
    raw = f"{len(stream)} {dt:.9f}\n"
    for i, q, packet, action in stream:
        fields = " ".join(map(str, packet))
        raw += f"{(i - start) / HZ:.9f} {q} {i} {fields} {action}\n"
    return raw.encode("ascii")


def simple(tape):
    dt, stream = tape
    first = stream[0][0]
    return dt, [((i - first) / HZ, q) for i, q, _, _ in stream]


if __name__ == "__main__":
    for label, rows in selected().items():
        print(
            label,
            len(rows),
            len(active(rows)),
            sum(r["blocked"] for r in rows),
            sum(bool(r["H"]["keys"]) for r in rows),
            sum(r["H"]["keys"] > 1 for r in rows),
            sum(r["B"]["q"] != r["H"]["q"] for r in rows),
        )
