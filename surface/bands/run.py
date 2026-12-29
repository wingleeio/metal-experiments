"""Reproduce the static column reduction and local compositor study without windows."""

from __future__ import annotations
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.compact.inputs import SIZES, positions
from surface.composition import run as driver
from surface.tile import confirm
from surface.tile.search import ROOT, digest, sha
from surface.finish.cost import encode
from lab.score import displacement

HERE = Path(__file__).resolve().parent
TEST = ROOT / "build/bands/test"
FILES = list(
    dict.fromkeys(
        [
            *(k for k in driver.FILES if not k.startswith("build/composition/")),
            *(
                "surface/bands/" + n
                for n in ("PLAN.md", "Plan.h", "Cache.h", "host.patch", "build.sh", "run.py")
            ),
            "build/bands/test",
            "build/bands/host.m",
            "build/bands/scroll.metallib",
            *("surface/composition/data/" + k + ".images.csv" for k in "ABD"),
        ]
    )
)


def inputs():
    s = driver.baseline.sequences()
    return {"A": s["A"], "B": s["D"], "C": s["D"], "D": s["D"]}


def checks(tapes):
    # The edge workload includes 1/65536 px steps, so use it to check
    # quantization against the cache, not to require a different hash on every step.
    for label, tape in [
        ("edge", positions("edge")),
        ("integer", tapes["A"]),
        ("cards", tapes["D"]),
        ("list", confirm.sequences()["list", "C"]),
    ]:
        for scale in (2, 1):
            for arm in "ABCD" if label == "integer" else "BCD":
                yield label, scale, arm, tape


def quality(data, original, stream, width, height):
    assert len(data) == len(original) == len(stream)
    largest = diff = 0
    peak = spread = 0.0
    real = old = extra = stuck = reverse = 0
    for i, (row, prior, (_, q)) in enumerate(zip(data, original, stream)):
        assert i == int(row["i"]) == int(prior["i"]) and q == int(row["q16"]) == int(prior["q16"])
        assert len(bytes.fromhex(row["sha256"])) == 32
        f = q % 65536
        error = int(row["max_error"])
        assert 0 <= error <= (2 if f else 0) and 0 <= int(row["different"]) <= width * height * 4, (
            i,
            row,
        )
        assert bool(error) == bool(int(row["different"])) and int(row["denominator"]) > 0
        changed = row["sha256"] != prior["sha256"]
        assert not changed or f, (i, row)
        diff += changed
        largest = max(largest, error)
        pos = int(row["numerator"]) / int(row["denominator"])
        base = int(prior["numerator"]) / int(prior["denominator"])
        peak = max(peak, abs(pos - f / 65536.0))
        spread = max(spread, abs(pos - base))
        assert peak <= 0.004, (i, row, peak)
        if i:
            a = row["sha256"] != data[i - 1]["sha256"]
            b = prior["sha256"] != original[i - 1]["sha256"]
            if q != old:
                stuck += b and not a
                reverse += (
                    displacement(q / 65536.0, old / 65536.0) * displacement((q >> 16) + pos, real) < 0
                    and abs(displacement((q >> 16) + pos, real)) > 0.004
                )
            else:
                extra += a and not b
        real, old = (q >> 16) + pos, q
    assert not stuck and not reverse, (stuck, reverse)
    return dict(
        count=len(data),
        integer=sum(not q % 65536 for _, q in stream),
        max_error=largest,
        peak_px=peak,
        max_pair_px=spread,
        hash_differences=diff,
        stuck=stuck,
        reverse=reverse,
        extra=extra,
        last=data[-1]["sha256"],
    )


def layout(record, width, limit):
    matched = re.fullmatch(r"width (\d+) storage (\d+) bands (\d+) bytes (\d+)((?: \d+-\d+)*)", record)
    assert matched, record
    w, storage, n, size = map(int, matched.groups()[:4])
    spans = [list(map(int, p.split("-"))) for p in matched.group(5).split()]
    assert w == width and n == len(spans) <= limit and size >= 4 * storage * 3074
    last = 0
    for left, right in spans:
        assert 0 <= last < left < right < width and right - left >= 80 and left % 8 == right % 8 == 0
        last = right
    assert storage == width - sum(b - a - 2 for a, b in spans)
    return dict(width=w, columns=storage, regions=n, bytes=size, spans=spans)


def verify_images(folder, tapes, collect=False):
    evidence = {}
    for label, scale, arm, tape in checks(tapes):
        key = f"{label}-{scale}-{arm}"
        scene = "cards" if label == "integer" else label
        width, height = SIZES[scene]
        path = folder / (key + ".images.csv")
        log = folder / (key + ".layout")
        if collect:
            result = subprocess.run(
                [TEST, arm, "audit", scene, str(scale)],
                input=encode(tape),
                cwd=ROOT,
                env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                timeout=240,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if result.returncode:
                sys.stderr.buffer.write(result.stderr)
                result.check_returncode()
            path.write_bytes(result.stdout)
            if arm != "A":
                # Keep the layout audit only. System diagnostics may contain host paths.
                lines = [l for l in result.stderr.decode().splitlines() if l.startswith("width ")]
                assert len(lines) == 1
                log.write_text(lines[0] + "\n")
        data = driver.read(path)
        if arm == "A":
            ref = driver.read(driver.HERE / "data/A.images.csv")
        else:
            ref = driver.read(folder / f"{label}-{scale}-B.images.csv")
        if label == "integer":
            assert data == driver.read(driver.HERE / "data/A.images.csv")
        if label == "cards" and scale == 2 and arm == "B":
            assert data == driver.read(driver.HERE / "data/D.images.csv")
        m = quality(data, ref, tape[1], width, height)
        if arm != "A":
            m.update(layout(log.read_text().strip(), width, {"B": 0, "C": 2, "D": 4}[arm]))
        m.update(sha256=sha(path), tape=digest(encode(tape)))
        if collect:
            print(key, m.get("columns"), m["hash_differences"], m["peak_px"], flush=True)
        evidence[key] = m
        if scale == 2 and label == ("integer" if arm == "A" else "cards"):
            evidence[arm] = m
    return evidence


@contextmanager
def selected():
    # Use the identical measured harness, block order and meter writer.
    saved = driver.TEST, driver.FILES, driver.inputs, driver.verify_images
    try:
        driver.TEST, driver.FILES, driver.inputs, driver.verify_images = (
            TEST,
            FILES,
            inputs,
            verify_images,
        )
        yield
    finally:
        driver.TEST, driver.FILES, driver.inputs, driver.verify_images = saved


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--images-only", action="store_true")
    a = p.parse_args()
    with selected():
        driver.run(a.folder.resolve(), a.images_only)
