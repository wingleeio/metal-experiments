"""Build the full-page control and compact, singly or doubly banked ring."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.edges import package as edge
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from engine.finish.build import replace

HERE = Path(__file__).resolve().parent
ARMS = "FSRD"


def trajectory(base, original):
    points, tapes, earlier = edge.trajectory(base, original)
    host = addon.host(
        HERE.name,
        ARMS,
        """        if arm in "SRD":
            assert info["fractional"] == info["whole"] == 0
        if arm in "RD":
            assert meta["checks"]["S"]["sha256"] == info["sha256"]
""",
    )
    host = replace(host, 'Path(name + ".tape")', '(Path("ring")/(name+".tape"))')
    host = replace(
        host,
        "    return dict(arm=k, width=int(w), height=int(h), storage=int(b))",
        """    layout = dict(arm=k, width=int(w), height=int(h), storage=int(b))
    if k == "S":
        (info,) = re.findall(r"^edges (\\d+) (\\d+) (\\d+) (\\d+)$",e.decode(),re.M)
        layout.update(zip(("buffers","pixels","runs","index_bytes"),map(int,info)))
    elif k in "RD":
        (info,) = re.findall(r"^ring (\\d+) (\\d+) (\\d+) (\\d+) (\\d+) (\\d+) (\\d+)$",e.decode(),re.M)
        layout.update(zip(("buffers","pixels","runs","index_bytes","solids","batches","buffer_bytes"),map(int,info)))
    return layout""",
    )
    files = addon.files(
        HERE,
        (
            "PLAN.md",
            "Adapter.h",
            "client.patch",
            "viewport.patch",
            "DMRows.h",
            "DMRing.h",
            "DMRingPage.h",
            "DMRingPage.m",
            "KERNEL.md",
            "CHOICE.md",
            "CheckRing.h",
        ),
        host,
    )
    for f, data in earlier.items():
        name = Path(f).name
        k = "ring/" + name
        if k in files or name == "RULE.md":
            continue
        if name == "Run.command":
            s = data.decode().replace("edges", "ring").replace("EDGES.sha256", "RING.sha256")
            data = replace(s, '"$src/DMEdgePage.m"', '"$src/DMEdgePage.m" "$src/DMRingPage.m"').encode()
        if name == "DirectTest.h":
            s = replace(
                data.decode(), '#import "CheckEdges.h"', '#import "CheckEdges.h"\n#import "CheckRing.h"'
            )
            s = replace(
                s,
                "            verifyEdges(table,",
                "            verifyRing(table, queue, flip, (unsigned)height);\n            verifyEdges(table,",
            )
            data = replace(s, "714 Q16 views", "1428 Q16 views").encode()
        files[k] = data
    return points, tapes, files


def files():
    with TemporaryDirectory() as temp:
        base = Path(temp) / "base"
        _, original = schedule.tape(cover.compile_owner(base, "G"))
        return trajectory(base, original)[2]


if __name__ == "__main__":
    addon.cli(HERE, files)
