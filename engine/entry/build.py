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
    source = replace(
        source, "    if (reset || s->count >=", "    if (reset || limit == 0. || s->count >="
    )
    return replace(source, "fmin(fabs(remain), 3.5)", "fmin(fabs(remain), limit)")


def generate(folder, mode):
    binary = finish.build(folder, "bounded")
    if mode == "base":
        return binary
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
