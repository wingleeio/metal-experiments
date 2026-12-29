"""Produce a verifiable offscreen kit without a UI or any recorded user events."""

from __future__ import annotations
import argparse, inspect, sys, subprocess
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.replica import package as base
from surface.relay import packets, run
from surface.relay.packets import ROOT, encode
from surface.tile.search import digest, sha

HERE = Path(__file__).resolve().parent
SOURCES = [
    *base.SOURCES,
    "src/Glide.h",
    *(
        "surface/relay/" + f
        for f in (
            "Relay.h",
            "Layer.h",
            "Pages.h",
            "bench.patch",
            "PLAN.md",
            "GEOMETRY.md",
            "OVERLAP.md",
            "paired/overlap.patch",
            "paired/bench.patch",
        )
    ),
]
COPIED = {
    "Check.command": "surface/relay/paired/Check.command",
    "suite.py": "surface/relay/paired/suite.py",
}


def modify(dest, src, change):
    subprocess.run(["patch", "-s", "-o", dest, src, change], cwd=ROOT, check=True)


@contextmanager
def overlap():
    original = packets.call
    with TemporaryDirectory() as td:
        folder = Path(td)
        modify(folder / "Relay.h", packets.HERE / "Relay.h", HERE / "overlap.patch")
        modify(folder / "replay.c", packets.HERE / "replay.c", HERE / "replay.patch")
        binary = folder / "check"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Isrc",
                "-O3",
                folder / "replay.c",
                "-lm",
                "-o",
                binary,
            ],
            cwd=ROOT,
            check=True,
        )

        def check(grids):
            stream = "".join(
                f"{n} " + " ".join(map(str, u)) + "\n" for n, z in enumerate(grids, 1) for u in z
            )
            rows = subprocess.check_output([binary], input=stream, text=True).splitlines()
            assert len(rows) == sum(map(len, grids))
            return iter(rows)

        try:
            packets.call = check
            yield
        finally:
            packets.call = original


def inputs():
    manual = run.inputs()
    with overlap():
        early = run.inputs()
    assert manual["B"] == early["B"]
    assert packets.simple(manual["H"]) == packets.simple(early["H"])
    return dict(S=manual["B"], **manual, J=early["H"])


def files(include_build=True):
    output = {
        k: (ROOT / p).read_bytes()
        for k, p in {**{s: s for s in SOURCES}, **COPIED}.items()
        if include_build or not p.startswith("build/")
    }
    code = base.shared().decode("ascii")
    helper = "HZ=120\n" + inspect.getsource(packets.encode) + "\n" + inspect.getsource(packets.simple)
    old = inspect.getsource(base.encode)
    assert code.count(old) == 1
    output["shared.py"] = code.replace(old, helper).encode("ascii")
    output["runcheck.py"] = base.launcher()
    for k, tape in inputs().items():
        output[f"input-{k}.txt"] = encode(tape)
    return output


def build(folder):
    data = files()
    folder.mkdir(parents=True, exist_ok=False)
    for name, b in data.items():
        p = folder / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    (folder / "Check.command").chmod(0o755)
    manifest = folder / "KIT.sha256"
    manifest.write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(manifest), folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder.resolve())
