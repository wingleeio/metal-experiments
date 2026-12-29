"""Audit the band geometry, full motion, every measured process and all matched pairs."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.bands import run
from surface.composition import report as base
from surface.tile.rank import checked_sources
from surface.compact.report import meter, write_table


def image_rows(info):
    for name, m in info.items():
        if len(name) == 1:
            continue
        scene, scale, arm = name.split("-")
        yield dict(
            scene=scene,
            scale=scale,
            arm=arm,
            columns=m.get("columns", 1531),
            regions=m.get("regions", 0),
            bytes=m.get("bytes"),
            **{
                k: m[k]
                for k in (
                    "count",
                    "integer",
                    "hash_differences",
                    "max_error",
                    "peak_px",
                    "max_pair_px",
                    "stuck",
                    "extra",
                    "reverse",
                )
            },
        )


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable Python assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    checked_sources(meta["source"], run.FILES)
    assert meta["order"] == [list(r) for r in run.driver.schedule()]
    assert not meta["meter_status"] and meta["meter_sha256"] == run.sha(folder / "energy.csv")
    tapes = run.inputs()
    assert meta["positions"] == {k: run.digest(run.encode(t)) for k, t in tapes.items()}
    images = run.verify_images(folder, tapes)
    assert meta["images"] == images
    for k in "BCD":
        m = images[k]
        assert all(m[name] == images[f"integer-2-{k}"][name] for name in ("spans", "columns", "bytes"))
    assert images["B"]["bytes"] > images["C"]["bytes"] > images["D"]["bytes"]
    pixels = list(image_rows(images))
    raw = meter(folder)
    end = 0
    rows = []
    for index, (block, arm, phase) in enumerate(run.driver.schedule(), 1):
        row, end = base.trial(folder, index, block, arm, phase, tapes, raw, images, end, bands=True)
        rows.append(row)
    assert len(rows) == 32 and len(pixels) == 26
    tables = base.tables(rows, ("AB", "AC", "AD", "BC", "BD", "CD"))
    tables["pixels.csv"] = pixels
    with TemporaryDirectory() as d:
        for name, v in tables.items():
            temp = Path(d) / name
            write_table(temp, v)
            if write:
                (folder / name).write_bytes(temp.read_bytes())
            else:
                assert (folder / name).read_bytes() == temp.read_bytes(), name
    return dict(
        processes=len(rows),
        frames=sum(r["frames"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
        checked=sum(r["count"] for r in pixels),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=run.HERE / "data")
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    print(json.dumps(verify(args.folder, args.write), sort_keys=True))
