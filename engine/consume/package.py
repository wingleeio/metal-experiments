"""Build four methods that include the last GPU write to the destination."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.ring import package as ring
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from engine.finish.build import replace

HERE = Path(__file__).resolve().parent
ARMS = "FPBT"


def trajectory(base, original):
    points, tapes, earlier = ring.trajectory(base, original)
    host = addon.host(
        HERE.name,
        ARMS,
        """        if arm in "BT":
            assert info["fractional"] == info["whole"] == 0
        if arm == "T":
            assert meta["checks"]["B"]["sha256"] == info["sha256"]
""",
    )
    host = replace(host, 'Path(name + ".tape")', '(Path("consume")/(name+".tape"))')
    host = replace(
        host,
        "    return dict(arm=k, width=int(w), height=int(h), storage=int(b))",
        """    layout = dict(arm=k, width=int(w), height=int(h), storage=int(b))
    if k in "BT":
        (info,) = re.findall(r"^ring (\\d+) (\\d+) (\\d+) (\\d+) (\\d+) (\\d+) (\\d+)$",e.decode(),re.M)
        layout.update(zip(("buffers","pixels","runs","index_bytes","solids","batches","buffer_bytes"),map(int,info)))
    return layout""",
    )
    files = addon.files(
        HERE,
        (
            "PLAN.md",
            "Destination.h",
            "Destination.metal",
        ),
        host,
    )
    for f, data in earlier.items():
        name = Path(f).name
        k = "consume/" + name
        if k in files or name in ("Adapter.h", "viewport.patch", "CHOICE.md", "KERNEL.md"):
            continue
        if name == "Run.command":
            s = (
                data.decode()
                .replace("-Iring ", "-Iconsume ")
                .replace("ring/", "consume/")
                .replace("=ring\n", "=consume\n")
                .replace("build/ring", "build/consume")
                .replace("RING.sha256", "CONSUME.sha256")
            )
            data = replace(
                s, 'patch -s -o "$out/Viewport.h" consume/Viewport.h <consume/viewport.patch\n', ""
            ).encode()
        if name == "client.patch":
            s = data.decode().replace("+++ ring.m", "+++ consume.m").replace("FSRD", "FPBT")
            data = replace(
                s,
                "Even a whole origin may have to restore filtered rows.",
                "A final destination is written on every accepted update.",
            ).encode()
        if name == "All.metal":
            data += b'\n#include "Destination.metal"\n'
        if name == "Viewport.h":
            s = data.decode()
            data = (
                s[: s.index("static DMViews *prepared;")]
                + "static id<MTLTexture> stageTexture;\nstatic unsigned completedLane(const Ticket *t, unsigned y) { (void)t; (void)y; return 0; }\n"
                + s[
                    s.index("static MTLRenderPassDescriptor *fullPass") : s.index(
                        "static void setupViewport"
                    )
                ]
                + '#import "Destination.h"\n'
                + s[s.index("static void viewportOrigins") :]
            ).encode()
        files[k] = data
    return points, tapes, files


def files():
    with TemporaryDirectory() as temp:
        base = Path(temp) / "base"
        _, original = schedule.tape(cover.compile_owner(base, "G"))
        return trajectory(base, original)[2]


if __name__ == "__main__":
    addon.cli(HERE, files)
