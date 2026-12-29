"""Create a relocatable two-slot replay with the fixed shaders and Dream library."""

from pathlib import Path
import argparse, sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.direct import package as direct
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from surface.relay.packets import ROOT
from surface.tile.search import digest, sha

HERE = Path(__file__).resolve().parent
SOURCES = [
    *direct.SOURCES,
    *(
        "surface/arrival/slots/" + k
        for k in (
            "PLAN.md",
            "triangle.dream",
            "Reuse.h",
            "client.patch",
            "header.patch",
            "build.sh",
            "ledger.m",
            "ledger.py",
        )
    ),
    *("build/slots/" + k for k in ("scroll.h", "libscroll.a", "direct.metallib")),
]


def runner():
    s = (direct.HERE / "host.py").read_text()
    # Reuse the same four positions in the replay with a different source pair.
    for old, new in [
        ('"NFXD"', '"DXMZ"'),
        ('"build/direct"', '"build/slots"'),
        ('"NFDX", "FXND", "XDFN", "DNXF"', '"DXMZ", "XZDM", "ZMXD", "MDZX"'),
        ("([NFXD])", "([DXMZ])"),
        ('"test",', '"ledger",\n                "Direct.h",'),
        ('if arm == "N":', 'if arm == "D":'),
        ('if arm != "N" and info["passed"]:', 'if info["passed"]:'),
        ('checks["N"]["last"]', 'checks["D"]["last"]'),
        (
            '        save()\n    if mode == "audit":',
            """        if arm in "MZ":
            assert meta["checks"][{"M":"D","Z":"X"}[arm]]["sha256"]==info["sha256"]
        save()
    if mode == "audit":""",
        ),
    ]:
        assert s.count(old) == 1, (old, s.count(old))
        s = s.replace(old, new)
    return s.encode()


def files(tapes, include_build=True):
    out = direct.files(tapes, include_build)
    out.update(
        {
            k: (ROOT / k).read_bytes()
            for k in SOURCES
            if k not in direct.SOURCES and (include_build or not k.startswith("build/"))
        }
    )
    out["Check.command"] = (HERE / "Check.command").read_bytes()
    out["compare.py"] = runner()
    return out


def build(folder):
    with TemporaryDirectory() as d:
        _, tapes = schedule.tape(cover.compile_owner(Path(d) / "G", "G"))
    payload = files(tapes)
    folder.mkdir(parents=True, exist_ok=False)
    for name, b in payload.items():
        p = folder / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    (folder / "Check.command").chmod(0o755)
    f = folder / "KIT.sha256"
    f.write_text("".join(f"{digest(payload[k])}  {k}\n" for k in sorted(payload)))
    print(sha(f), folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder.resolve())
