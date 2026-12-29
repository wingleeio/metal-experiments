"""Add the precompiled column comparison to a component kit."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon, package as component
from surface.tile.search import digest, sha

HERE = Path(__file__).resolve().parent
SOURCES = (
    "PLAN.md",
    "All.metal",
    "DMColumns.h",
    "DMColumns.m",
    "DMColumns.metal",
    "check.m",
    "header.patch",
    "client.patch",
    "Run.command",
)


ARMS = "FPLB"


def files():
    match = """        if arm in "LB":
            assert meta["checks"]["F"]["sha256"]==info["sha256"]
"""
    runner = addon.host(HERE.name, ARMS, match)
    marker = "    return dict(arm=k, width=int(w)"
    assert runner.count(marker) == 1
    runner = runner.replace(
        marker,
        r"""    counts=re.findall(r"^instances (\d+)$",e.decode(),re.M)
    assert len(counts)==int(k in "LB")
    return dict(instances=int(counts[0]) if counts else 1,arm=k, width=int(w)""",
    )
    return addon.files(HERE, SOURCES, runner)


if __name__ == "__main__":
    addon.cli(HERE, files)
