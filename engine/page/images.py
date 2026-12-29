"""Verify the layer tree against the real source plus an offscreen Metal consumer."""

from __future__ import annotations
import argparse, csv, gzip, io, json, os, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.page.report import sha, write_rows, OUT, HERE, ROOT, BUILT
from surface.arrival import images as reference, interrupt
from surface.bands.run import quality

OLD = HERE.parent / "entry" / "layer"
SRC = (
    "engine/page/images.py",
    "engine/page/DMPagePaint.h",
    "engine/page/prepare.py",
    "engine/page/build.sh",
    "surface/arrival/images.py",
    "surface/arrival/interrupt.py",
    "surface/bands/run.py",
    "surface/relay/Pages.h",
    "surface/relay/Layer.h",
    "surface/center/Center.h",
    "surface/arrival/narrow/Narrow.h",
    "engine/entry/layer/environment.json",
)


def tests():
    for name, scale, ops in reference.schedules():
        yield name, scale, ops
    for scale in (1, 2):
        yield "cancel-" + str(scale), scale, interrupt.script()[0]


def read(b):
    return list(csv.DictReader(io.StringIO(b.decode())))


def audit(p, collect, quick=False):
    old = json.loads((OLD / "environment.json").read_text())
    meta_path = p / "images.json"
    if collect:
        p.mkdir(parents=True, exist_ok=True)
        if meta_path.exists():
            raise FileExistsError(meta_path)
        recorded = json.loads((p / "environment.json").read_text())
        assert recorded["generated"] == {n: sha(OUT / n) for n in BUILT}
        for h in (
            "Relay.h",
            "Layer.h",
            "Events.h",
            "Glide.h",
            "DMEntry.h",
            "DMCadence.h",
            "DMFinish.h",
            "gpu.m",
        ):
            assert sha(ROOT / "build/admit/C" / h) == old["source"]["build/admit/C/" + h], h
        m = dict(compiled=sha(OUT / "check-images"), sources={n: sha(ROOT / n) for n in SRC}, data={})
    else:
        m = json.loads(meta_path.read_text())
    assert m["sources"] == {n: sha(ROOT / n) for n in SRC}
    assert (
        m["compiled"] == json.loads((p / "environment.json").read_text())["generated"]["check-images"]
    )
    results = []
    for name, scale, ops in tests():
        if quick and not name.startswith("interrupt-"):
            continue
        prev = name + "-C"
        path = OLD / (prev + ".images.csv")
        req = reference.encode(ops)
        spec = old["images"][prev]
        assert reference.digest(req) == spec["input"] and spec["scale"] == scale
        assert sha(path) == spec["sha256"]
        baseline = path.read_bytes()
        rows = read(baseline)
        frames = [(i / 120, int(v["q16"])) for i, v in enumerate(rows)]
        assert len(rows) == spec["count"]
        # The full GPU paint already ran on all 16 timelines. Rebuild all
        # through the new path. Exercise the center-stretched tree with
        # both painters on the two long scripts and both shorter fixtures.
        compact = name in ("continuous-0", "mixed-0") or name.startswith(("interrupt-", "cancel-"))
        for k in "CND" if compact else "C":
            key = name + "-" + k
            out = p / (key + ".csv.gz")
            if collect:
                b = subprocess.check_output(
                    [OUT / "check-images", "R", str(scale), "0", "1000000"],
                    env={**os.environ, "PAINT": k, "MTL_DEBUG_LAYER": "1"},
                    cwd=ROOT,
                    input=req,
                    timeout=300,
                )
                out.write_bytes(gzip.compress(b, mtime=0))
            b = gzip.decompress(out.read_bytes())
            info = dict(sha256=sha(out), scale=scale, input=spec["input"], prior=prev)
            if collect:
                m["data"][key] = info
            else:
                assert m["data"][key] == info
            images = read(b)
            stats = quality(images, rows, frames, 1531, 961)
            assert stats["max_error"] <= 1 and stats["peak_px"] < 0.004
            # A layer tree must see the same bytes from either preparation.
            if k == "C":
                assert b == baseline, key
            if k == "D":
                assert b == gzip.decompress((p / (name + "-N.csv.gz")).read_bytes()), key
            results.append(dict(scenario=name, arm=k, scale=scale, **stats))
            if collect:
                print(key, len(images), stats["hash_differences"], stats["peak_px"], flush=True)
    assert len(m["data"]) == len(results) == (6 if quick else 28)
    if collect:
        meta_path.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    write_rows(results, p / "images.csv", collect)
    for arm in "CND":
        v = [j for j in results if j["arm"] == arm]
        print(
            arm,
            "frames, integer, changed vs full, peak",
            sum(a["count"] for a in v),
            sum(a["integer"] for a in v),
            sum(a["hash_differences"] for a in v),
            max(a["peak_px"] for a in v),
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, nargs="?", default=HERE / "m5")
    cli.add_argument("--collect", action="store_true")
    cli.add_argument("--quick", action="store_true")
    a = cli.parse_args()
    audit(a.output, a.collect, a.quick)
