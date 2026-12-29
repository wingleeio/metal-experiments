"""Build the portable full-delivery power replication."""

from __future__ import annotations
import argparse, inspect, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.cost import package as cost
from surface.switch import run as channel
from surface.balance import run as prior
from surface.relay.packets import ROOT
from surface.tile.search import sha, digest

HERE = Path(__file__).resolve().parent
EXTRA = [
    "surface/switch/client.m",
    "surface/switch/meter.patch",
    "surface/balance/client.patch",
    "surface/arrival/power/client.patch",
    "surface/arrival/power/PLAN.md",
]
FILES = (
    "KIT.sha256",
    "build/paired/client",
    "build/paired/test",
    "build/paired/meter",
    "build/paired/scroll.metallib",
    "build/paired/client.m",
    "build/paired/bench.m",
)
SEED = 20965817


def protocol():
    head = f"""from __future__ import annotations
import json,os,select,subprocess
from pathlib import Path
from contextlib import contextmanager
from random import Random
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build/paired"
FILES = {FILES!r}
PIECES, ROUNDS = 64,16
CLIENTS = "SsRr"
GAP = {channel.GAP!r}
QUIET = {channel.QUIET!r}
FIELDS = {channel.FIELDS!r}
HEADER = {channel.HEADER!r}

"""
    order = (
        inspect.getsource(prior.order)
        .replace("35941053", str(SEED))
        .replace('"Jj"', '"Rr"')
        .replace('"jJ"', '"rR"')
    )
    assert "Jj" not in order and "Rr" in order
    return (
        head
        + inspect.getsource(channel.Lines)
        + "\n\n"
        + inspect.getsource(channel.client)
        + "\n\n"
        + order
    ).encode()


def files(include_build=True):
    data = cost.files(include_build)
    for k in ("input-J.txt", "input-B.txt", "runcheck.py", "suite.py"):
        del data[k]
    data.update({k: (ROOT / k).read_bytes() for k in EXTRA})
    data["protocol.py"] = protocol()
    data["host.py"] = (HERE / "host.py").read_bytes()
    s = data["Check.command"].decode()
    compile = s[s.index("xcrun clang") : s.index("xcrun clang -O2")]
    s = (
        s[: s.index("xcrun clang -O2")]
        + """patch -s -o "$out/balanced.m" surface/switch/client.m <surface/balance/client.patch
patch -s -o "$out/client.m" "$out/balanced.m" <surface/arrival/power/client.patch
patch -s -o "$out/meter.m" lab/energy.m <surface/switch/meter.patch
"""
        + compile.replace('"$out/bench.m"', '"$out/client.m"').replace('"$out/test"', '"$out/client"')
        + """xcrun clang -O2 -std=gnu11 -Wall -Wextra -Werror -fobjc-arc "$out/meter.m" -framework Foundation \\
  -framework QuartzCore -o "$out/meter"
exec /usr/bin/python3 -B host.py "$@"
"""
    )
    data["Check.command"] = s.encode()
    return data


def build(dest):
    data = files()
    dest.mkdir(parents=True, exist_ok=False)
    for k, b in data.items():
        p = dest / k
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    (dest / "Check.command").chmod(0o755)
    manifest = dest / "KIT.sha256"
    manifest.write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(manifest), dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder.resolve())
