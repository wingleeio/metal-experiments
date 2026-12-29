"""Check both demo sizes and backing scales against the manual cache."""

from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.relay.paired import package
from surface.relay import packets, run
from surface.tile.search import save, sha, digest

ROOT = packets.ROOT
HERE = package.HERE
FILES = (
    "surface/relay/paired/layouts.py",
    "surface/relay/paired/package.py",
    "surface/relay/paired/replay.patch",
    "surface/relay/packets.py",
    "surface/relay/replay.c",
    "lab/fixtures/continuous.csv",
    "lab/fixtures/mixed.csv",
)


def check(folder, kit=None):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    collect = kit is not None
    if collect:
        folder.mkdir(exist_ok=False, parents=True)
        binary = kit.resolve() / "build/paired/test"
        manifest = kit.resolve() / "KIT.sha256"
    else:
        manifest = HERE / "m5/KIT.sha256"
    record = folder / "environment.json"
    source = {k: sha(ROOT / k) for k in FILES}
    if collect:
        meta = dict(source=source, kit=sha(manifest), client=sha(binary))
    else:
        meta = json.loads(record.read_text())
        assert meta["source"] == source and meta["kit"] == sha(manifest)
        assert (
            meta["client"]
            == json.loads((HERE / "m5/environment.json").read_text())["source"]["build/paired/test"]
        )
    with package.overlap():
        grids = packets.selected(
            [(f + "-0", list(packets.grid(f))) for f in (*packets.FIXTURES, "interrupt")]
        )
    results = {}
    for scene, w, h in (("cards", 1531, 961), ("list", 1440, 900)):
        for scale in (1, 2):
            for name, grid in grids.items():
                rows = grid if name.startswith("interrupt") else packets.active(grid)
                manual = None
                for arm in "BJ":
                    tag = f"{scene}-{scale}-{name[:-2]}-{arm}"
                    tube = packets.tape(rows, "B" if arm == "B" else "H")
                    data = packets.encode(tube)
                    output = folder / (tag + ".images.csv")
                    layout = folder / (tag + ".layout")
                    if collect:
                        r = subprocess.run(
                            [binary, arm, "audit", scene, str(scale)],
                            input=data,
                            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                            capture_output=True,
                            cwd=binary.parents[2],
                            timeout=240,
                        )
                        if r.returncode:
                            sys.stderr.buffer.write(r.stderr)
                            r.check_returncode()
                        logs = [s for s in r.stderr.decode().splitlines() if s.startswith("width ")]
                        assert len(logs) == 1
                        layout.write_text(logs[0] + "\n")
                        output.write_bytes(r.stdout)
                    images = run.driver.read(output)
                    if arm == "B":
                        manual = images
                    stats = run.bands.quality(images, manual, packets.simple(tube)[1], w, h)
                    assert stats["max_error"] <= 1 and not stats["hash_differences"], (tag, stats)
                    results[tag] = dict(
                        **stats,
                        **run.bands.layout(layout.read_text().strip(), w, 0),
                        sha256=sha(output),
                        tape=digest(data),
                    )
                    if collect:
                        print(tag, len(images), stats["peak_px"], flush=True)
    if collect:
        save(record, dict(**meta, images=results))
    else:
        assert meta["images"] == results
    print(
        sum(x["count"] for x in results.values()),
        "images, manual and handoff match on both scales. Worst error",
        max(x["peak_px"] for x in results.values()),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=HERE / "layouts")
    p.add_argument("--kit", type=Path, help="Collect using an already built portable handoff kit")
    args = p.parse_args()
    check(args.folder.resolve(), args.kit)
