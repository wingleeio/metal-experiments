"""Build and check a small extension to the pinned four-way component replay."""

import argparse, subprocess
from pathlib import Path
from engine import package as component
from surface.tile.search import digest, sha


def host(name, arms, match):
    s = (component.direct.HERE / "host.py").read_text()
    assert len(set(arms)) == len(arms) == 4 and arms[0] == "F"
    old_orders = '"NFDX", "FXND", "XDFN", "DNXF"'
    orders = old_orders.translate(str.maketrans("NFDX", arms))
    for old, new in [
        ('"NFXD"', f'"{arms}"'),
        ('"build/direct"', f'"build/{name}"'),
        (old_orders, orders),
        ("([NFXD])", f"([{arms}])"),
        ('"test",', '"test",\n                "Direct.h",\n                "check",'),
        ('"KIT.sha256",', f'"KIT.sha256",\n        "{name.upper()}.sha256",'),
        ('if arm == "N":', 'if arm == "F":'),
        ('if arm != "N" and info["passed"]:', 'if info["passed"]:'),
        ('checks["N"]["last"]', 'checks["F"]["last"]'),
        (
            '        save()\n    if mode == "audit":',
            match
            + """        assert info["passed"] and info["error_px"] < 0.004
        save()
    if mode == "audit":""",
        ),
    ]:
        assert s.count(old) == 1, old
        s = s.replace(old, new)
    return s


def files(here, sources, runner):
    out = {f"{here.name}/{k}": (here / k).read_bytes() for k in sources}
    out[f"{here.name}/host.py"] = runner.encode()
    return out


def build(folder, here, payload, existing):
    if not existing:
        component.build(folder)
    assert (folder / "KIT.sha256").is_file()
    out = folder / here.name
    out.mkdir(exist_ok=existing)
    for k, b in payload.items():
        (folder / k).write_bytes(b)
    (out / "Run.command").chmod(0o755)
    shader = f"{here.name}/direct.metallib"
    subprocess.run(
        ["xcrun", "metal", "-std=metal3.0", "-O3", "-Iengine", "-o", shader, f"{here.name}/All.metal"],
        cwd=folder,
        check=True,
    )
    payload[shader] = (folder / shader).read_bytes()
    f = folder / f"{here.name.upper()}.sha256"
    f.write_text("".join(f"{digest(payload[k])}  {k}\n" for k in sorted(payload)))
    print(sha(f), folder)


def cli(here, files):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--extend", action="store_true", help="use a prebuilt component kit")
    a = p.parse_args()
    build(a.folder.resolve(), here, files(), a.extend)
