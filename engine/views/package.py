"""Add the precompiled viewport comparison to a component kit."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import addon, package as component
from surface.tile.search import digest, sha

HERE = Path(__file__).resolve().parent
SOURCES = (
    "PLAN.md",
    "All.metal",
    "DMViews.h",
    "DMViews.m",
    "DMViews.metal",
    "check.m",
    "Viewport.h",
    "client.patch",
    "Run.command",
)


ARMS = "FVDC"


def files():
    match = """        if arm in "DC":
            assert meta["checks"][{"D":"F","C":"V"}[arm]]["sha256"]==info["sha256"]
"""
    result = addon.files(HERE, SOURCES, addon.host(HERE.name, ARMS, match))
    # Pin the exact version measured before direct painting was added.
    for name in ("DMViews.h", "DMViews.m"):
        result["views/" + name] = (HERE / "recorded" / name).read_bytes()
    return result


if __name__ == "__main__":
    addon.cli(HERE, files)
