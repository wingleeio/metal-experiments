#!/usr/bin/env python3
"""Exercise contact after a longer silent interval without changing any deltas."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
from fixture import fixture


def generate():
    header, *rows = fixture().splitlines()
    result = [header]
    for line in rows:
        t, event, position, flags = map(int, line.split(","))
        shift = event // 2_000_000 * 2_000_000
        result.append(f"{t + shift},{event + shift},{position},{flags}")
    return "\n".join(result) + "\n"


if __name__ == "__main__":
    Path(__file__).with_suffix(".csv").write_text(generate())
