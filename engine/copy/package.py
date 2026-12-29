"""Build four methods that include the last GPU write to the destination."""

from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon
from engine.consume import package as prev
from surface.arrival.admission import schedule
from surface.arrival.phase import cover
from engine.finish.build import replace

HERE = Path(__file__).resolve().parent
ARMS = "FCHK"


def trajectory(base, original):
    points, tapes, earlier = prev.trajectory(base, original)
    host = addon.host(
        HERE.name,
        ARMS,
        """        if arm == "H":
            assert meta["checks"]["C"]["sha256"] == info["sha256"]
""",
    )
    host = replace(host, 'Path(name + ".tape")', '(Path("copy")/(name+".tape"))')
    files = addon.files(HERE, ("PLAN.md", "DMTransfer.h", "Target.h"), host)
    for f, data in earlier.items():
        name = Path(f).name
        k = "copy/" + name
        if k in files or name in ("Destination.h", "Destination.metal"):
            continue
        if name == "Run.command":
            data = (
                data.decode()
                .replace("consume", "copy")
                .replace("CONSUME.sha256", "COPY.sha256")
                .encode()
            )
        if name == "client.patch":
            s = data.decode().replace("+++ consume.m", "+++ copy.m").replace("FPBT", "FCHK")
            s = replace(
                s,
                "lane, backing, stores, exposed, crossed;",
                "lane, backing, stores, exposed, crossed, transfer;",
            )
            s = replace(s, 'stores,exposed,crossed");', 'stores,exposed,crossed,transfer");')
            s = replace(s, r',%u,%u,%u\n", i,', r',%u,%u,%u,%u\n", i,')
            data = replace(s, "t.exposed,t.crossed);", "t.exposed,t.crossed,t.transfer);").encode()
        if name == "All.metal":
            code = (
                (HERE.parents[1] / "surface/arrival/dispatch/write.metal").read_text().split("\n", 1)[1]
            )
            data = replace(data.decode(), '#include "Destination.metal"', code).encode()
        if name == "Viewport.h":
            data = replace(data.decode(), '#import "Destination.h"', '#import "Target.h"').encode()
        files[k] = data
    return points, tapes, files


def files():
    with TemporaryDirectory() as temp:
        base = Path(temp) / "base"
        _, original = schedule.tape(cover.compile_owner(base, "G"))
        return trajectory(base, original)[2]


if __name__ == "__main__":
    addon.cli(HERE, files)
