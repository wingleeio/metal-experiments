"""Record adjacent whole-device power with the benchmark stopped.

No subtraction or adjustment to the paired in-run meters. The adjacent
samples can capture other work and cannot identify a particular client.
"""

import argparse, csv, gzip, hashlib, io, json, math, subprocess
from pathlib import Path
from statistics import median

COUNT = 60


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode(raw):
    rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(io.StringIO(raw.decode()))]
    assert len(rows) == COUNT
    assert all(
        r["end"] > r["start"] and math.isfinite(r["end"]) and math.isfinite(r["start"]) for r in rows
    )
    assert all(a["end"] == b["start"] for a, b in zip(rows, rows[1:]))
    for channel in ("gpu_mj", "alt_gpu_mj"):
        assert all(r[channel] >= 0 and math.isfinite(r[channel]) for r in rows)
    # The work Mac reports only GPU Energy. An optional all-zero
    # channel is unavailable evidence, never a valid power reduction.
    assert sum(r["gpu_mj"] for r in rows) > 0
    return rows


def collect(binary, out):
    if out.exists() or out.with_suffix(".json").exists():
        raise FileExistsError(out)
    proc = subprocess.Popen([str(binary.resolve()), "--residency"], stdout=subprocess.PIPE)
    try:
        raw = b"".join(proc.stdout.readline() for _ in range(COUNT + 1))
    finally:
        proc.terminate()
        result = proc.wait(timeout=15)
    assert not result
    samples = decode(raw)
    out.write_bytes(raw)
    meta = dict(meter=digest(binary.read_bytes()), sha256=digest(raw))
    out.with_suffix(".json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    print(out.name, COUNT, "intervals", round(samples[-1]["end"] - samples[0]["start"], 3), "seconds")


def verify(folder):
    meta = json.loads((folder / "environment.json").read_text())

    def edge(i, key):
        g, n, _, k = meta["schedule"][i]
        with gzip.open(folder / f"{g}-{n}-{k}.log.gz", "rt") as f:
            return json.loads(f.readline())[key]

    for name in ("before", "after"):
        path = folder / ("context-" + name + ".csv")
        info = json.loads(path.with_suffix(".json").read_text())
        raw = path.read_bytes()
        assert info["sha256"] == digest(raw) and info["meter"] == meta["built"]["energy"]
        rows = decode(raw)
        seconds = rows[-1]["end"] - rows[0]["start"]
        gap = (
            (edge(0, "start") - rows[-1]["end"])
            if name == "before"
            else (rows[0]["start"] - edge(-1, "end"))
        )
        assert gap >= 0
        rates = [r["gpu_mj"] / (r["end"] - r["start"]) for r in rows]
        print(
            meta["machine"],
            name,
            "elapsed s",
            round(seconds, 2),
            "gap s",
            round(gap, 2),
            "GPU mW (two counters), interval median and max",
            *(
                round(sum(r[c] for r in rows) / seconds, 2)
                if any(r[c] for r in rows)
                else "unavailable"
                for c in ("gpu_mj", "alt_gpu_mj")
            ),
            round(median(rates), 2),
            round(max(rates), 2),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path", type=Path, help="Capture CSV for --sample or verified measurement directory"
    )
    parser.add_argument("--sample", type=Path, help="Path to the compiled lab/energy.m meter")
    args = parser.parse_args()
    if args.sample:
        collect(args.sample, args.path)
    else:
        verify(args.path)
