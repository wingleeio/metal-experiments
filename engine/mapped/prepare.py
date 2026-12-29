"""Reuse the exact input, adaptive admission and three-target lease code."""

from pathlib import Path
import runpy

here = Path(__file__).resolve().parent
base = Path("build/delivery")
base.mkdir(exist_ok=True)
parent = runpy.run_path(str(here.parent / "delivery/prepare.py"))
s, change = parent["s"], parent["change"]
s = change(s, 'strchr("FMKD",', 'strchr("MDRC",')
s = change(
    s,
    """    method = strchr("MD",variant) ? 'M' : 'B';
    arm = strchr("KD",variant) ? 'K' : 'F';""",
    """    method = 'M';
    arm = variant == 'D' ? 'K' : 'F';""",
)
s = change(
    s,
    "static MTLRenderPassDescriptor *desc[Destinations];",
    """static MTLRenderPassDescriptor *desc[Destinations];
#include "ClientMapped.h"
""",
)
s = change(
    s,
    "        setupViewport();",
    """        if (mapped()) {
            setupMapped();
        } else {
        setupViewport();""",
)
s = change(s, "    double setup = cpu()", "    }\n    double setup = cpu()")
s = change(
    s,
    "            pass = desc[i % Destinations];",
    """            if (mapped()) {
                Tick warm = {.q = (i & 1) << 15};
                mappedFrame(&warm,i % Destinations);
                continue;
            }
            pass = desc[i % Destinations];""",
)
s = change(
    s,
    "held[v].until <= decision && rows[last - 1].caEnd > 0",
    "held[v].until <= decision && (mapped() || rows[last - 1].caEnd > 0)",
)
s = change(
    s,
    """    stageTexture = dest[pos];
    pass = desc[pos];
    viewportFrame(r, k, NULL);
    assert(target == dest[pos] && pending[k] == r);""",
    """    if(mapped()) {
        // A CPU write occupies no position on the GPU command queue.
        j->slot = N;
        mappedFrame(r,pos);
    } else {
        stageTexture = dest[pos];
        pass = desc[pos];
        viewportFrame(r, k, NULL);
        assert(target == dest[pos] && pending[k] == r);
    }""",
)
s = change(s, "        finishSlot(k, NULL);", "        if (!mapped()) finishSlot(k, NULL);")
s = change(
    s,
    "    readTarget(hex);",
    """    readTarget(hex);
    if (variant=='R')
        for (unsigned i=0; i<Destinations; ++i) assert([patches releaseSlot:i reader:nil]);""",
)
Path("build/mapped/Run.m").write_text(s)
