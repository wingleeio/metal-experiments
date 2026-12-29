"""Split input delivery, layer updates and image sampling on a nominal 120 Hz clock."""

from __future__ import annotations

from pathlib import Path
import subprocess, sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.relay import packets
from surface.relay.paired import package

HERE = Path(__file__).resolve().parent
ROOT = packets.ROOT
TICK = 1000000
HZ = 120
FIELDS = "q pending call available accepted mutations callbacks installs early animated".split()
ARMS = "JR"


def gates(raw, phase, delay, where):
    assert 0 <= phase < 8334 and delay in (0, 5, 10, 20, 50)
    blocks = []
    if delay == 0:
        return blocks
    for i, (delivery, event, _, flags) in enumerate(raw):
        if not i or not flags & 1 or (event - raw[i - 1][1] < 40000 and not flags & 4):
            continue
        t = (delivery - phase) * HZ
        first = ((t + TICK - 1) // TICK) * TICK
        a = {"lead": first, "before": t, "after": first + TICK}[where] - 1000 * HZ
        b = a + delay * 1000 * HZ
        if blocks and blocks[-1][1] >= a:
            blocks[-1] = (blocks[-1][0], b)
        else:
            blocks.append((a, b))
    return blocks


def timeline(name, phase=0, delay=0, where="lead"):
    raw = packets.script(name)
    blocked = gates(raw, phase, delay, where)
    ops = []
    for i, (delivery, event, offset, flags) in enumerate(raw, 1):
        t = (delivery - phase) * HZ
        when = next((end for begin, end in blocked if begin <= t < end), t)
        ops.append((when, 0, i, (1, when, i, event, offset, flags)))
    for tick in range((raw[-1][0] + 350000) * HZ // TICK + 1):
        t = tick * TICK
        if t < (raw[0][0] - phase) * HZ:
            continue
        pause = any(begin <= t < end for begin, end in blocked)
        ops.append((t, 1, 0, (0, tick, int(pause), 0, 0, 0)))
    return [r for _, _, _, r in sorted(ops)]


def compile_native(folder):
    package.modify(folder / "Relay.h", packets.HERE / "Relay.h", package.HERE / "overlap.patch")
    binary = folder / "events"
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            "-Isrc",
            f"-I{folder}",
            HERE / "replay.c",
            "-lm",
            "-o",
            binary,
        ],
        cwd=ROOT,
        check=True,
    )
    return binary


def evaluate(traces, binary):
    raw = "".join(
        f"{i} " + " ".join(map(str, r)) + "\n" for i, ops in enumerate(traces, 1) for r in ops
    )
    z = iter(subprocess.check_output([binary], input=raw, text=True).splitlines())
    for ops in traces:
        result = []
        current = 0
        prior = -1
        for code, t, a, event, q, flags in ops:
            if code:
                assert a == current + 1 and t >= prior
                current = a
                prior = t
                latest = (q, flags)
                continue
            assert current and t * TICK >= prior
            prior = t * TICK
            params = list(map(int, next(z).split()))
            n = len(FIELDS)
            assert len(params) == 2 * n
            sample = dict(tick=t, blocked=a, available=current)
            for k, items in zip(ARMS, (params[:n], params[n:])):
                v = sample[k] = dict(zip(FIELDS, items))
                assert v["available"] == current and 0 < v["accepted"] <= current
                assert 0 <= v["q"] < 3072 * 65536
                if a:
                    assert not v["call"]
                else:
                    assert v["accepted"] == current
                if not latest[1] & 1:
                    assert latest[0] == v["q"] and not v["pending"]
                if k == "J":
                    assert not v["early"]
            result.append(sample)
        assert all(result[-1][k]["q"] == latest[0] and not result[-1][k]["pending"] for k in ARMS)
        yield result
    assert next(z, None) is None


def normal(name, phase, events, reference):
    assert len(events) == len(reference), (name, phase, len(events), len(reference))
    for e, v in zip(events, reference):
        assert e["tick"] == v["tick"] and not e["blocked"]
        for k in ARMS:
            assert e[k]["q"] == v["reference"] and e[k]["pending"] == bool(v["pending"]), (
                name,
                phase,
                e,
                v,
            )
    return dict(
        name=name,
        phase=phase,
        frames=len(events),
        **{
            f"{a}_{k}": events[-1][a][k]
            for a in ARMS
            for k in ("callbacks", "mutations", "early", "installs")
        },
    )


def phases(binary):
    entries = [(n, 8333 * i // 32) for i in range(32) for n in (*packets.FIXTURES, "interrupt")]
    data = [timeline(n, phase) for n, phase in entries]
    ref = packets.selected(
        [(f"{n}-{phase}-0", list(packets.grid(n, phase=phase))) for n, phase in entries]
    )
    results = list(evaluate(data, binary))
    return [
        normal(n, phase, script, ref[f"{n}-{phase}-0"]) for (n, phase), script in zip(entries, results)
    ]


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        binary = compile_native(Path(d))
        rows = phases(binary)
        print(len(rows), "checks", sum(r["frames"] for r in rows), "samples")
        for r in rows[:3]:
            print(r)
