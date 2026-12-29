"""Sample every vertical origin at an integer and an independent fractional phase."""

from __future__ import annotations
from pathlib import Path
import argparse, json, sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.relay import run, packets
from surface.center.report import checked_sources
from surface.tile.search import save

FILES = run.FILES + ["surface/relay/sweep.py"]


def stages():
    # Odd coprime multiplier so adjacent origins sample unrelated fractions.
    for frac in (True, False):
        for half in range(2):
            label = ("fraction" if frac else "whole") + str(half)
            series = []
            for i in range(1536):
                y = half * 1536 + i
                f = ((40503 * y + 17) % 65536 or 1) if frac else 0
                q = y * 65536 + f
                series.append((i, q, (i + 1, round(i * 1.0e6 / 120), q, 2, 0), 1))
            yield label, (13.0, series)


def scan(folder, collect=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    env = folder / "sweep.json"
    if collect:
        folder.mkdir(parents=True, exist_ok=False)
        meta = dict(source={k: run.sha(run.ROOT / k) for k in FILES})
    else:
        meta = json.loads(env.read_text())
        checked_sources(meta["source"], FILES)
    out = {}
    failures = 0
    for label, tape in stages():
        rows, info = run.extract(folder, label + "-", "B", tape, collect)
        assert len(rows) == len(tape[1])
        errors = []
        peak = 0.0
        for i, (row, (_, q, _, _)) in enumerate(zip(rows, tape[1])):
            assert (int(row["i"]), int(row["q16"])) == (i, q)
            assert len(bytes.fromhex(row["sha256"])) == 32
            diff = abs(int(row["numerator"]) / int(row["denominator"]) - (q & 65535) / 65536)
            peak = max(diff, peak)
            if int(row["max_error"]) > int(bool(q & 65535)) or diff > 0.004:
                errors.append(q)
        out[label] = dict(**info, peak=peak, failed=errors)
        print(
            label, len(rows), "failures", len(errors), "examples", errors[:5], "peak", peak, flush=True
        )
        failures += len(errors)
    if collect:
        save(env, dict(**meta, images=out))
    else:
        assert meta["images"] == out
    return failures


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=packets.HERE / "sweep")
    p.add_argument("--collect", action="store_true")
    args = p.parse_args()
    if scan(args.folder, args.collect):
        raise SystemExit(1)
