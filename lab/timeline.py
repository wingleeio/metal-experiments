#!/usr/bin/env python3
"""Optional Zeron plot of the four first-run stops, aligned on the final movement."""

import csv, gzip, json, math
from pathlib import Path
from gesture import packets, windows
from score import ROOT, displacement, sha


def trace(name):
    file = ROOT / "lab/data/mixed" / (name + "-01.json")
    m = json.loads(file.read_text())
    source = file.with_suffix(".csv.gz")
    assert sha(source) == m["trace_sha256"]
    with gzip.open(source, "rt") as f:
        frames = [
            {k: float(v) for k, v in r.items()} for r in csv.DictReader(f) if float(r["commit"]) > 0
        ]
    return m["epoch"], frames


def segment(run, last, dest):
    epoch, data = run

    def relative(r, key):
        return round((r[key] - epoch) * 1000 - last / 1000, 4)

    positions = [
        (relative(r, "actual"), round(abs(displacement(dest, r["visual_offset"])), 5))
        for r in data
        if r["actual"] > 0
    ]
    previous = max(i for i, (t, _) in enumerate(positions) if t <= -250)
    visible = [(max(-250, t), y) for t, y in positions[previous:] if t <= 125]
    assert visible[-1][1] == 0 and all(0 <= b[1] <= a[1] for a, b in zip(visible, visible[1:]))
    lost = [
        round(relative(r, "target"), 2)
        for r in data
        if r["shown"] and not r["actual"] and -250 <= relative(r, "target") <= 125
    ]
    points = "{" + ",".join("{%s,%s}" % (t, y) for t, y in visible) + "}"
    return points, lost, max(y for _, y in visible)


def generate():
    raw = trace("raw")
    glide = trace("linear")
    parts = []
    for _, _, last, dest in windows(packets(ROOT / "lab/fixtures/mixed.csv")):
        a, _, v = segment(raw, last, dest)
        b, lost, w = segment(glide, last, dest)
        bars = "{" + ",".join(map(str, lost)) + "}"
        parts.append("{ raw=%s, glide=%s, drops=%s, dy=%s }" % (a, b, bars, math.ceil(max(v, w) / 4)))
    assert len(parts) == 4
    script = (
        "local traces = { "
        + ",\n".join(parts)
        + " }\n"
        + Path(__file__).with_suffix(".luau").read_text()
    )
    return dict(title="The end of a flick", script=script)


if __name__ == "__main__":
    print(json.dumps(generate()))
