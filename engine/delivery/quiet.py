"""Check the optional M5 repeat's starting conditions against REPEAT.md."""

import argparse, json
from pathlib import Path

from context import decode, digest

HERE = Path(__file__).resolve().parent


def inspect(sample, meter):
    raw = sample.read_bytes()
    meta = json.loads(sample.with_suffix(".json").read_text())
    assert digest(raw) == meta["sha256"] and meta["meter"] == meter
    rows = decode(raw)
    dt = rows[-1]["end"] - rows[0]["start"]
    means = [sum(r[c] for r in rows) / dt for c in ("gpu_mj", "alt_gpu_mj")]
    count = sum(r["gpu_mj"] < 1500 * (r["end"] - r["start"]) for r in rows)
    ok = min(means) > 0 and max(means) < 750 and count >= 57
    print(
        sample.parent.name,
        sample.name,
        "mW",
        *(round(a, 2) for a in means),
        "intervals under 1.5 W",
        count,
        "qualifies",
        ok,
    )
    return ok, rows[0]["start"], rows[-1]["end"]


def check():
    full = HERE / "m5"
    other = HERE / "m5-repeat"
    meta = json.loads((full / "environment.json").read_text())
    meter = meta["built"]["energy"]
    selected, _, end = inspect(full / "context-before.csv", meter)
    assert not selected
    _, start, after = inspect(full / "context-after.csv", meter)
    assert start > end
    attempts = sorted((HERE / "samples").glob("*.csv"))
    for sample in attempts:
        selected, start, finish = inspect(sample, meter)
        assert not selected and start >= after
        after = finish
    if other.exists():
        second = json.loads((other / "environment.json").read_text())
        for key in ("built", "machine", "schedule", "images"):
            assert second[key] == meta[key], key
        selected, start, finish = inspect(other / "context-before.csv", meter)
        assert selected and start >= after
        _, start, _ = inspect(other / "context-after.csv", meter)
        assert start > finish


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--screen", type=Path)
    a = p.parse_args()
    if a.screen:
        m = json.loads((HERE / "m5" / "environment.json").read_text())
        passed, _, _ = inspect(a.screen, m["built"]["energy"])
        raise SystemExit(0 if passed else 3)
    check()
