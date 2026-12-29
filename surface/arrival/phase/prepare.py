"""Generate isolated R, P and D owners without mutating any previously measured code."""

from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock
from surface.arrival.clock import ROOT, package, packets

HERE = Path(__file__).resolve().parent
ARMS = "RPD"


def prepare(folder, arm):
    assert arm in ARMS
    folder.mkdir(exist_ok=False, parents=True)
    relay = folder / "Relay.h"
    arrive = folder / "Arrival.h"
    glide = ROOT / "src/Glide.h"
    package.modify(relay, packets.HERE / "Relay.h", package.HERE / "overlap.patch")
    if arm == "D":
        relay.rename(folder / "original.h")
        package.modify(relay, folder / "original.h", HERE / "relay.patch")
        package.modify(folder / "Glide.h", glide, HERE / "glide.patch")
    else:
        (folder / "Glide.h").write_bytes(glide.read_bytes())
    if arm == "R":
        arrive.write_bytes((clock.HERE / "Arrival.h").read_bytes())
    else:
        package.modify(arrive, clock.HERE / "Arrival.h", HERE / "clock.patch")
    for name in ("Events.h", "client.m", "replay.c"):
        (folder / name).write_bytes((clock.HERE / name).read_bytes())


def native(folder, arm):
    prepare(folder, arm)
    binary = folder / "replay"
    flags = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O3", f"-I{folder}"]
    subprocess.run([*flags, folder / "replay.c", "-lm", "-o", binary], check=True)
    test = folder / "test"
    subprocess.run([*flags, ROOT / "tests/arrival.c", "-lm", "-o", test], check=True)
    subprocess.run([test], check=True, capture_output=True)
    if arm != "R":
        check = folder / "check"
        subprocess.run([*flags, HERE / "check.c", "-lm", "-o", check], check=True)
        subprocess.run([check], check=True)
    return binary


if __name__ == "__main__":
    native(Path(sys.argv[1]).resolve(), sys.argv[2])
