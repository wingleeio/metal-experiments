"""Use the first completed Smooth run of each workload, including every charged submission."""

import csv
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "floor")]
from stop_pixels import recover, sha

CASES = {
    "list": ("surface/stop/data/contact0", 1083, 1440, 900),
    "cards": ("surface/baseline/data/cards", 1093, 1531, 961),
}
SIZES = {**{k: v[-2:] for k, v in CASES.items()}, "edge": (801, 127)}


def positions(scene):
    if scene == "edge":
        # Deliberately narrow last group. Guard rows, fractional glyphs, and wrap.
        q = [
            65536 * p + f
            for p in (0, 1, 95, 96, 2866, 2945, 3070, 3071)
            for f in (0, 1, 255, 8192, 32768, 33001, 65535)
        ]
        return 1.0, [(i / 100, v) for i, v in enumerate(q)]
    directory, count, w, h = CASES[scene]
    base = ROOT / directory
    meta = json.loads((base / "extended-01.json").read_text())
    path = base / "extended-01.csv.gz"
    assert sha(path) == meta["trace_sha256"]
    assert meta["label"] == "extended" and meta["submitted"] == count
    assert (meta["width"], meta["height"]) == (w, h)
    assert not meta["exit_status"] and not meta["unknown"]
    assert "glide-map" in meta["args"] and "extend" in meta["args"]
    with gzip.open(path, "rt") as stream:
        rows = [r for r in csv.DictReader(stream) if int(r["measured"]) and float(r["commit"])]
    t0 = meta["start"]
    sequence = [(float(r["commit"]) - t0, recover(r["visual_offset"])) for r in rows]
    assert len(sequence) == count and all(b[0] > a[0] for a, b in zip(sequence, sequence[1:]))
    d = meta["end"] - t0
    assert 0 <= sequence[0][0] < sequence[-1][0] < d < 20
    return d, sequence


def encoded(scene):
    duration, sequence = positions(scene)
    return (
        f"{len(sequence)} {duration:.9f}\n" + "".join(f"{dt:.9f} {q}\n" for dt, q in sequence)
    ).encode("ascii")


if __name__ == "__main__":
    sys.stdout.buffer.write(encoded(sys.argv[1]))
