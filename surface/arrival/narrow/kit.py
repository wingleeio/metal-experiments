"""Produce identical no-window geometry checks for two Apple GPUs."""

from __future__ import annotations
import argparse, json, sys
from tempfile import TemporaryDirectory
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock, images, interrupt
from surface.arrival.narrow import scan
from surface.relay.paired import package, report
from surface.relay.packets import ROOT
from surface.tile.search import sha, digest

HERE = Path(__file__).resolve().parent
SOURCES = list(
    dict.fromkeys(
        [
            *package.SOURCES,
            "surface/arrival/Arrival.h",
            "surface/arrival/Events.h",
            "surface/arrival/client.m",
            *(
                "surface/arrival/narrow/" + f
                for f in ("PLAN.md", "Narrow.h", "bench.patch", "client.patch")
            ),
        ]
    )
)


def direct(qs):
    for i, q in enumerate(qs, 1):
        yield (1, i * 1000000 - 120000, i, i * 1000000 // 120, q, 2)
        yield (0, i, 0, 0, 0, 0)


def catalog():
    probe = [15896426, 15918676, 15937550]
    for center in (0, 241, 1024, 1536, 2048, 3072):
        for i in range(-6, 7):
            y = (center + i) % 3072
            probe.extend((y << 16, (y << 16) + ((40503 * y + 17) % 65536 or 1)))
    specs = {
        "probe": list(direct(probe)),
        "whole": list(direct(i << 16 for i in range(3072))),
        "fraction": list(direct((i << 16) + ((40503 * i + 17) % 65536 or 1) for i in range(3072))),
    }
    for name, scale, ops in images.schedules():
        if scale == 2 and not name.startswith("interrupt"):
            specs[name] = ops
    specs["interrupt"] = clock.timeline("interrupt")
    specs["cancel"] = interrupt.script()[0]
    with TemporaryDirectory() as tmp:
        binary = clock.compile_native(Path(tmp))
        traces = clock.evaluate(list(specs.values()), binary)
        return {
            name: (images.encode(ops), [t["R"]["q"] for t in r])
            for (name, ops), r in zip(specs.items(), traces)
        }


def files(jobs, include_build):
    data = {k: (ROOT / k).read_bytes() for k in SOURCES if include_build or not k.startswith("build/")}
    data.update({k: (HERE / k).read_bytes() for k in ("Check.command", "scan.py")})
    data["schedule.txt"] = ("".join(k + "\n" for k in jobs)).encode()
    for k, (payload, qs) in jobs.items():
        data[f"jobs/{k}.txt"] = payload
        data[f"jobs/{k}.q16"] = ("".join(str(q) + "\n" for q in qs)).encode()
    return data


def build(folder):
    data = files(catalog(), True)
    folder.mkdir(exist_ok=False, parents=True)
    for key, b in data.items():
        p = folder / key
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    (folder / "Check.command").chmod(0o755)
    manifest = folder / "KIT.sha256"
    manifest.write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(manifest), folder)


def verify(folder):
    manifest = folder / "KIT.sha256"
    jobs = catalog()
    checked = files(jobs, False)
    source = report.manifest(manifest)
    assert set(source) == set(SOURCES) | set(checked)
    old = report.manifest(ROOT / "surface/relay/paired/m5/KIT.sha256")
    for k, v in source.items():
        if k in checked:
            assert v == digest(checked[k]), k
        else:
            assert k.startswith("build/tile/") and old[k] == v, k
    assert json.loads((folder / "environment.json").read_text())["kit"] == sha(manifest)
    return scan.study(folder, jobs)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build", type=Path)
    p.add_argument("folders", type=Path, nargs="*")
    args = p.parse_args()
    if args.build:
        build(args.build.resolve())
    else:
        for f in args.folders or [HERE / "m4", HERE / "m5"]:
            verify(f.resolve())
