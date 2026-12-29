"""Build the cached GPU and two privately patched versions from the confirmed motion."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.entry import package as motion
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from engine.finish.build import replace

HERE = Path(__file__).resolve().parent
ARMS = "FASD"


def trajectory(base, original):
    points, tapes, earlier = motion.trajectory(base, original)
    host = addon.host(
        HERE.name,
        ARMS,
        """        if arm in "SD":
            assert info["fractional"] == info["whole"] == 0
        if arm == "D":
            assert meta["checks"]["S"]["sha256"] == info["sha256"]
""",
    )
    host = replace(host, 'Path(name + ".tape")', '(Path("edges")/(name+".tape"))')
    host = replace(
        host,
        "    return dict(arm=k, width=int(w), height=int(h), storage=int(b))",
        """    layout = dict(arm=k, width=int(w), height=int(h), storage=int(b))
    if k in "SD":
        (info,) = re.findall(r"^edges (\\d+) (\\d+) (\\d+) (\\d+)$",e.decode(),re.M)
        layout.update(zip(("buffers","pixels","runs","index_bytes"),map(int,info)))
    return layout""",
    )
    files = addon.files(
        HERE,
        (
            "PLAN.md",
            "Adapter.h",
            "client.patch",
            "viewport.patch",
            "DMEdges.h",
            "DMEdgePage.h",
            "DMEdgePage.m",
            "CheckEdges.h",
        ),
        host,
    )
    for f, data in earlier.items():
        name = Path(f).name
        k = "edges/" + name
        if k in files or name == "RULE.md":
            continue
        if name == "Run.command":
            s = data.decode().replace("entry", "edges").replace("ENTRY.sha256", "EDGES.sha256")
            s = replace(
                s,
                "flags=(",
                """patch -s -o "$out/Viewport.h" edges/Viewport.h <edges/viewport.patch
flags=(""",
            )
            data = replace(s, '"$src/DMViews.m"', '"$src/DMViews.m" "$src/DMEdgePage.m"').encode()
        if name == "DirectTest.h":
            s = replace(data.decode(), "#pragma once", '#pragma once\n#import "CheckEdges.h"')
            data = replace(
                s,
                "        }\n    assert(calls == 7);",
                """            verifyEdges(table, queue, flip, (unsigned)height);
        }
    puts("714 Q16 views read from leased buffers with Metal");
    assert(calls == 7);""",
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
