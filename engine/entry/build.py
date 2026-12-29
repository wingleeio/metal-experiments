"""Generate a controlled variant of the measured bounded finish."""

from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from engine.finish import build as finish

RULES = dict(base="DMOriginal", rise="DMRise", three="DMThree", native="DMNative", both="DMNativeThree")


def transform(source, mode):
    if mode == "base":
        return source
    carry = mode == "carry"
    stable = mode in ("steady", "carry")
    if stable:
        mode = "both"
    replace = finish.replace
    source = '#include "DMEntry.h"\n' + source
    source = replace(
        source,
        "    const double interval = event - s->lastEvent;",
        """    const double interval = event - s->lastEvent;
    const double limit = kind == DMBounded && s->ready
                           ? dmEntryLimit("""
        + RULES[mode]
        + """, dx, fabs(glideDelta(s->lastTarget, s->y, period)),
                                          interval, nominal, ended)
                           : 3.5;""",
    )
    if stable:
        source = replace(
            source, "    bool ready, ending;", "    bool ready, ending;\n    unsigned regular;"
        )
        marker = "static inline double tailWithDelay("
        source = replace(source, marker, '#include "DMCadence.h"\n' + marker)
        source = replace(
            source,
            "    const double limit = kind == DMBounded && s->ready",
            """    const bool stable = dmOnePerTick(&s->regular,
        kind == DMBounded && s->ready && momentum && !ended && dx * s->direction >= 0.,
        dx, dt, interval, nominal);
    const double limit = stable""",
        )
        if carry:
            source = replace(
                source,
                "    s->lastFrame = frame;\n    s->lastTarget = target;\n    // An empty",
                """    s->lastFrame = frame;
    const double prior = fabs(glideDelta(s->lastTarget, s->y, period));
    s->lastTarget = target;
    // An empty""",
            )
            source = replace(
                source,
                "    if (reset || s->count >=",
                """    if (stable && dmCarry(s, prior, dx, frame, nominal, period, reset)) return s->y;
    if (reset || s->count >=""",
            )
    source = replace(
        source, "    if (reset || s->count >=", "    if (reset || limit == 0. || s->count >="
    )
    return replace(source, "fmin(fabs(remain), 3.5)", "fmin(fabs(remain), limit)")


def generate(folder, mode):
    binary = finish.build(folder, "bounded")
    if mode == "base":
        return binary
    if mode in ("steady", "carry"):
        shutil.copyfile(HERE / "DMCadence.h", folder / "DMCadence.h")
    p = folder / "Glide.h"
    p.write_text(transform(p.read_text(), mode))
    shutil.copyfile(HERE / "DMEntry.h", folder / "DMEntry.h")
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
