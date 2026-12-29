"""Compare both measured timing settings and enforce the release image gate."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.coast import check, capture
from surface.coast.capture import HERE, ROOT, SCENES, write_table
from surface.finish.replay import sha


def gate(stats):
    manual, keys, contact = stats
    assert [r["mode"] for r in stats] == list("MKI")
    assert keys["images"] == keys["same_as_manual"] == manual["images"] > 0
    assert not any(
        r["reversals"]
        or r["repeats"]
        or r["bad_integer"]
        or r["over_one"]
        or r["over_004"]
        or r["max_end_px"]
        for r in stats
    )
    assert contact["images"] == 3 * keys["cases"]


def verify(folder):
    result = check.check(folder)
    gate(result["results"])
    return result


def archive():
    active = HERE / "data"
    older = HERE / "named-linear"
    primary = verify(active)
    assert (older / "plans.csv").read_bytes() == (active / "plans.csv").read_bytes()
    # Resolve only the archived header. The rest of the experiment is the
    # same source, and neither C nor Objective-C in the archive is executed.
    meta = json.loads((older / "sources.json").read_text())
    src = meta["sources"]
    assert set(src) == set(capture.FILES + ["surface/coast/check.py"])
    for key, checksum in src.items():
        path = older / "Layer.h" if key == "surface/coast/Layer.h" else ROOT / key
        assert checksum == sha(path)
    extra = "    motion.timingFunction = [CAMediaTimingFunction functionWithName:kCAMediaTimingFunctionLinear];\n"
    assert (older / "Layer.h").read_text().replace(extra, "") == (HERE / "Layer.h").read_text()
    assert meta["library"] == json.loads((active / "sources.json").read_text())["library"]
    data = []
    for scene in SCENES:
        file = scene + ".txt"
        assert (older / file).read_bytes() == (active / file).read_bytes()
        group = {}
        for line in (older / file).read_text().splitlines():
            i, n, *ys = line.split()
            assert int(n) == len(ys)
            group[tuple(map(float, ys))] = int(i)
        path = older / (scene + ".csv")
        assert sha(path) == meta["images"][scene]
        data.extend(check.read_scene(path, scene, group))
    stats = check.describe(data)
    assert stats[1]["same_as_manual"] < stats[1]["images"] and stats[1]["bad_integer"] > 0
    with TemporaryDirectory() as d:
        for name, rows in (("summary.csv", stats), ("images.csv", data)):
            file = Path(d) / name
            write_table(file, rows)
            assert file.read_bytes() == (older / name).read_bytes()
    return dict(
        images=primary["images"],
        eligible=primary["eligible"],
        extra=primary["replaceable"],
        manual_matches=primary["results"][1]["same_as_manual"],
        named_matches=stats[1]["same_as_manual"],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("fresh", type=Path, nargs="?")
    args = p.parse_args()
    if args.fresh:
        gate(check.check(args.fresh, collect=True)["results"])
        print("Full-frame keyframes, guard rows and contact passed.")
    else:
        print(json.dumps(archive(), sort_keys=True))
