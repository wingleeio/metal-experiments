"""Audit an exported cross-device run without building or launching its executable."""

from __future__ import annotations
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
from surface.replica import package, suite
from surface.center import run, report
from surface.center.run import sha, digest, encode, ROOT


def sources(folder, meta, choices):
    manifest = folder / "KIT.sha256"
    files = package.files(False, archived=True, tapes=choices)
    expected = set(package.SOURCES) | set(files)
    lines = manifest.read_text().splitlines()
    checks = {name: value for value, name in (s.split("  ", 1) for s in lines)}
    assert len(lines) == len(checks) and set(checks) == expected
    assert all(len(bytes.fromhex(v)) == 32 for v in checks.values())
    for name, data in files.items():
        assert checks[name] == digest(data), name
    assert sha(manifest) == meta["source"]["KIT.sha256"]
    assert set(meta["source"]) == set(suite.FILES)
    assert all(len(bytes.fromhex(v)) == 32 for v in meta["source"].values())
    assert checks["build/tile/scroll.metallib"] == meta["source"]["build/replica/scroll.metallib"]
    # The exact library, patched renderers and shader were already recorded
    # during the in-tree measurement. The link product depends on the SDK.
    measured = json.loads((run.HERE / "data/environment.json").read_text())["source"]
    for name in sorted(expected - set(files)):
        if name in measured:
            assert measured[name] == checks[name], name
    with TemporaryDirectory() as d:
        source = Path(d) / "bench.m"
        subprocess.run(
            ["patch", "-s", "-o", source, "surface/center/bench.m", HERE / "bench.patch"],
            cwd=ROOT,
            check=True,
        )
        assert sha(source) == meta["source"]["build/replica/bench.m"]
    return files


def verify(folder, write=False):
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    meta = json.loads((folder / "environment.json").read_text())
    choices = run.inputs()
    files = sources(folder, meta, choices)
    assert meta["order"] == [list(r) for r in suite.schedule()]
    assert not meta["meter_status"] and meta["meter_sha256"] == sha(folder / "energy.csv")
    # The portable driver reads a text tape at nanosecond precision.
    # Reconstruct its time base, including the serialization roundoff.
    tapes = {}
    for k in suite.ARMS:
        duration, stream = choices["A" if k == "A" else "B"]
        tapes[k] = round(duration, 9), [(round(t, 9), q) for t, q in stream]
    assert files["input-S.txt"] == encode(tapes["S"]) == encode(tapes["B"]) == encode(tapes["F"])
    assert meta["positions"] == {k: digest(encode(t)) for k, t in tapes.items()}
    images = suite.verify_images(folder, tapes)
    assert images == meta["images"]
    raw = report.meter(folder)
    end = 0
    rows = []
    for i, (b, k, p) in enumerate(suite.schedule(), 1):
        r, end = report.trial(folder, i, b, k, p, tapes, raw, images, end, phases=len(suite.PHASES))
        rows.append(r)
    out = report.tables(rows, suite)
    with TemporaryDirectory() as d:
        for name, values in out.items():
            path = Path(d) / name
            report.write_table(path, values)
            if write:
                (folder / name).write_bytes(path.read_bytes())
            else:
                assert (folder / name).read_bytes() == path.read_bytes(), name
    return dict(
        os=meta["os"],
        machine=meta["machine"],
        trials=len(rows),
        commands=sum(r["frames"] + r["app_draws"] for r in rows),
        images=sum(r["frames"] for r in rows),
        seconds=round(sum(r["seconds"] for r in rows), 3),
        checked=sum(m["count"] for m in images.values() if isinstance(m, dict)) + 2 * 3072,
        kit=meta["source"]["KIT.sha256"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="*", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    found = []
    for folder in args.folders or [HERE / "m5", HERE / "m4"]:
        m = verify(folder.resolve(), args.write)
        print(json.dumps(m, sort_keys=True))
        found.append(m["kit"])
    assert len(set(found)) == 1
