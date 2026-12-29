"""Compile a handoff for a nearly due sample on an existing moving layer."""

import argparse, subprocess, sys, shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.entry import build
from engine.finish.build import replace

HERE = Path(__file__).resolve().parent


def generate(folder):
    binary = build.generate(folder, "carry")
    shutil.copyfile(HERE / "DMAnchor.h", folder / "DMAnchor.h")
    a = folder / "Arrival.h"
    s = replace(a.read_text(), "#include <Relay.h>", '#include "DMAnchor.h"')
    s = replace(s, "target - now < .001 ||", "target - now <= .000001 ||")
    s = replace(s, "    RelayState before;", "    RelayState before;\n    bool anchored;")
    s = replace(s, "    bool replacement;", "    bool replacement, anchored;")
    s = replace(
        s,
        "    c->armedFor = p->target;",
        "    c->armedFor = p->target;\n    c->anchored = p->anchored;",
    )
    needle = "    if (!out->after.autonomous && !replacement) return false;"
    s = replace(
        s,
        needle,
        needle
        + """
    // Preserve the already committed key when the available lead is too
    // short. The first changed key is at least one full period away.
    out->anchored = replacement ? c->anchored : target-now < .001;
    // Repeated deliveries share the same first key. Recompute the later
    // keys from the same baseline. Let the callback handle ineligible input.
    if (out->anchored && (!out->after.autonomous ||
        !dmAnchor(replacement ? &c->before : s, tick, &out->curve)))
        return false;""",
    )
    a.write_text(s)
    subprocess.run(
        [
            "cc",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-std=c11",
            f"-I{folder}",
            folder / "replay.c",
            "-lm",
            "-o",
            binary,
        ],
        check=True,
    )
    return binary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    generate(cli.parse_args().out.resolve())
