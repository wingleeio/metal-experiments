"""Map actual positive tail positions to full-size hardware image readbacks."""

import argparse
import csv
import gzip
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "floor"), str(ROOT / "lab"), str(ROOT / "scripts")]
from stop_pixels import recover, UNIT
from score import sha, displacement
from analyze import positive, write_table
from gesture import packets, windows

PATHS = ("glide", "map", "extended", "worker")


def sequences(name):
    return extract(HERE / "data" / name, PATHS, name == "contact1")


def extract(folder, paths, cards):
    env = json.loads((folder / "environment.json").read_text())
    events = packets(ROOT / "lab/fixtures/continuous.csv")
    for label in paths:
        for i in range(1, len(env["schedule"]) + 1):
            trial = f"{label}-{i:02}"
            meta = json.loads((folder / (trial + ".json")).read_text())
            assert not meta["exit_status"] and not meta["unknown"] and meta["hz"] == 120
            assert ("--cards" in meta["args"]) == cards
            assert (meta["width"], meta["height"]) == ((1531, 961) if cards else (1440, 900))
            assert "--prepaint" not in meta["args"]
            integer = label in ("original", "raw")
            assert ("--metal4" in meta["args"]) == (not integer)
            mode = "retained" if integer else "glide-linear" if label == "glide" else "glide-map"
            assert mode in meta["args"]
            data = folder / (trial + ".csv.gz")
            assert sha(data) == meta["trace_sha256"]
            with gzip.open(data, "rt") as f:
                rows = [{k: float(v) for k, v in t.items()} for t in csv.DictReader(f)]
            frames = positive([t for t in rows if t["commit"] and t["measured"]])
            for leg, (start, end, last, dest) in enumerate(windows(events), 1):
                active = [
                    j
                    for j, t in enumerate(frames)
                    if int(t["event_flags"]) & 1 and start <= (t["sampled"] - meta["epoch"]) * 1e6 < end
                ]
                assert active and active[0] > 0 and active == list(range(active[0], active[-1] + 1))
                timeline = frames[active[0] - 1 : active[-1] + 1]
                positions = [(t["actual"], recover(t["visual_offset"])) for t in timeline]
                if integer:
                    assert all(q % UNIT == 0 for _, q in positions)
                assert positions[-1][1] == recover(dest)
                yield label, trial, leg, positions


def offsets(items):
    return sorted({q for label, trial, leg, positions in items for _, q in positions})


def summarize(name, path):
    items = list(sequences(name))
    w, h = (1531, 961) if name == "contact1" else (1440, 900)
    allowed = [(163581293, 2)] if name == "contact0" else []
    return images(items, path, PATHS, w, h, allowed)


def images(items, path, paths, w, h, residual_check=None):
    with path.open() as stream:
        pixels = list(csv.DictReader(stream))
    assert [int(r["q16"]) for r in pixels] == offsets(items)
    table = {}
    residuals = []
    for t in pixels:
        q = int(t["q16"])
        assert int(t["bytes"]) == 4 * w * h and int(t["comparisons"]) == 3
        residual = int(t["max_error"])
        assert residual >= 0
        if q % UNIT == 0:
            assert residual == 0 and not int(t["changed_bytes"])
        if residual > int(q % UNIT != 0):
            residuals.append((q, residual))
        assert re.fullmatch("[0-9a-f]{64}", t["sha256"])
        den = int(t["denominator"])
        assert den > 0
        projection = q // UNIT + int(t["numerator"]) / den
        assert abs(projection - q / UNIT) < 0.005
        table[q] = (projection, t["sha256"])
    # Keep the failed one-level check visible. Four implementations agreed
    # on all channels here. The separate ideal integer-row blend did not.
    if residuals:
        print("Blend residuals beyond one level", residuals, file=sys.stderr)
    if residual_check is not None:
        assert residuals == residual_check
    tails = []
    for label, trial, leg, positions in items:
        equal, changed, wrong = 0, 0, 0
        biggest = peak = last = gap = 0.0
        motion = [0.0]
        for (t0, q0), (t1, q1) in zip(positions, positions[1:]):
            a, b = table[q0], table[q1]
            step = displacement(b[0], a[0])
            expected = displacement(q1 / UNIT, q0 / UNIT)
            biggest = max(biggest, abs(step - expected))
            peak = max(peak, abs(step))
            wrong += step * expected < -1.0e-9
            dt = t1 - t0
            assert dt > 0
            last += dt
            if a[1] == b[1]:
                equal += 1
            else:
                changed += 1
                gap = max(last, gap)
                last = 0.0
            if dt > 1.5 / 120:
                motion.append(0.0)
            motion.append(step)
        motion.append(0.0)
        total = sum(map(abs, motion))
        assert total > 0
        variation = sum(abs(a - b) for a, b in zip(motion, motion[1:])) / total
        tails.append(
            dict(
                label=label,
                trial=trial,
                leg=leg,
                transitions=len(positions) - 1,
                changed=changed,
                equal=equal,
                backwards=wrong,
                max_step_px=peak,
                max_error_px=biggest,
                max_change_interval_ms=1000 * gap,
                variation_per_px=variation,
            )
        )
    results = []
    for label in paths:
        group = [t for t in tails if t["label"] == label]
        row = dict(
            label=label,
            tails=len(group),
            distinct_images=len(
                {table[q][1] for key, _, _, ts in items if key == label for _, q in ts}
            ),
        )
        for key in ("transitions", "changed", "equal", "backwards"):
            row[key] = sum(t[key] for t in group)
        for key in ("max_step_px", "max_error_px", "max_change_interval_ms"):
            row[key] = max(t[key] for t in group)
        row["median_variation_per_px"] = median(t["variation_per_px"] for t in group)
        results.append(row)
    return {"images.csv": results, "image_tails.csv": tails}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", choices=("contact0", "contact1"))
    p.add_argument("--readback", type=Path)
    a = p.parse_args()
    if not a.readback:
        print(*offsets(sequences(a.folder)), sep="\n")
    else:
        for f, rows in summarize(a.folder, a.readback).items():
            write_table(a.readback.with_name(a.readback.stem + "-" + f), rows)
