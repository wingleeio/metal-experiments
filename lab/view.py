#!/usr/bin/env python3
"""Make a self-contained frame viewer. The data never leaves this Mac."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path


def read_trial(path):
    m = json.loads(path.read_text())
    trace = path.with_suffix(".csv.gz")
    if hashlib.sha256(trace.read_bytes()).hexdigest() != m["trace_sha256"]:
        raise ValueError(f"Hash mismatch in {trace}")
    frames = []

    def ms(t):
        return round(1000 * (t - m["start"]), 4)

    def elapsed(r, a, b, scale):
        return round((r[b] - r[a]) * scale, 3) if r[b] >= r[a] > 0 else None

    previous = None
    unwrapped = 0.0
    last_shown = None
    with gzip.open(trace, "rt") as f:
        for raw in csv.DictReader(f):
            r = {k: float(v) for k, v in raw.items()}
            if not r["measured"]:
                continue
            presented = r["shown"] and r["actual"] > 0
            committed = r["commit"] > 0
            physical = r.get("visual_offset", r["offset"])
            sample = r.get("source_offset", r["offset"])
            if committed:
                if previous is not None:
                    unwrapped += (sample - previous + 1536) % 3072 - 1536
                previous = sample
            image = unwrapped + ((physical - sample + 1536) % 3072 - 1536)
            r["finish"] = max(r["returned"], r["present_end"])
            state = (
                "shown"
                if presented
                else ("zero" if r["shown"] else ("unknown" if committed else "skip"))
            )
            frames.append(
                dict(
                    i=int(r["i"]),
                    t=ms(r["callback"]),
                    s=state,
                    code=int(r["code"]),
                    x=round(unwrapped, 4) if committed else None,
                    y=round(image, 4) if presented else None,
                    phase=int(r.get("event_flags", 0)),
                    cpu=elapsed(r, "callback", "finish", 1e6),
                    gpu=elapsed(r, "gpu_start", "gpu_end", 1e6),
                    fetch=elapsed(r, "fetch", "ready", 1e3) if "fetch" in r and "ready" in r else None,
                    presented_ms=ms(r["actual"]) if presented else None,
                    age=elapsed(r, "input", "actual", 1e3) if presented else None,
                    dt=round((r["actual"] - last_shown[0]) * 1000, 3)
                    if presented and last_shown
                    else None,
                    dy=round((physical - last_shown[1] + 1536) % 3072 - 1536, 4)
                    if presented and last_shown
                    else None,
                    offset=round(physical, 4) if committed else None,
                    source=round(sample, 4) if committed else None,
                    margin=round((r["deadline"] - r["present_end"]) * 1e3, 3)
                    if r["deadline"] and r["present_end"]
                    else None,
                )
            )
            if presented:
                last_shown = (r["actual"], physical)
    if not frames:
        raise ValueError("No measured callbacks in " + path.name)
    if (
        sum(r["s"] == "shown" for r in frames) != m["positive"]
        or sum(r["s"] == "zero" for r in frames) != m["zero"]
    ):
        raise ValueError("Summary and frame counts disagree.")
    return dict(
        title=m["suite"] + " / " + m["trial"],
        worker="demand" in m["args"],
        width=m["width"],
        height=m["height"],
        hz=m["hz"],
        api="Retained · edge feedback"
        if m.get("edge_width")
        else "Metal 4"
        if "--metal4" in m["args"]
        else "Classic Metal",
        duration=round((m["end"] - m["start"]) * 1000, 3),
        positive=m["positive"],
        zero=m["zero"],
        count=m["submitted"],
        unknown=m["unknown"],
        frames=frames,
        has_source="source_offset" in r,
    )


def build(paths, output):
    js = json.dumps([read_trial(p) for p in paths], separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    template = Path(__file__).with_name("trace.html").read_text()
    output.write_text(template.replace("/*TRIALS*/null", js))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", nargs="+", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("trace-view.html"))
    args = parser.parse_args()
    build(args.trials, args.output)
    print(args.output)
