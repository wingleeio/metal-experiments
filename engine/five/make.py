"""Build the 5-increment variant alongside the unmodified bounded control."""

from pathlib import Path
import shutil, subprocess, sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.finish import build

HERE = Path(__file__).resolve().parent


def compile_policy(folder, owner=False):
    binary = build.build(folder, "bounded" if owner else "replay")
    shutil.copyfile(HERE / "DMFive.h", folder / "DMFive.h")
    p = folder / "Glide.h"
    s = p.read_text()
    # Keep the same control and the same eligibility test. Only substitute
    # the fourth comparison, or the owner policy when compiling the handoff.
    key = "dmFinish(d.distance, age, nominal, kind == DMBounded ? .4 : .5, &w)"
    new = "dmFive(d.distance, age, nominal, &w)"
    if not owner:
        new = "(kind == DMBounded ? dmFinish(d.distance, age, nominal, .4, &w) : " + new + ")"
    p.write_text('#include "DMFive.h"\n' + build.replace(s, key, new))
    flags = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O3", f"-I{folder}"]
    test = folder / "signed"
    subprocess.run([*flags, HERE / "test.c", "-lm", "-o", test], check=True)
    subprocess.run([test], check=True)
    src = folder / "replay.c" if owner else build.HERE / "replay.c"
    subprocess.run([*flags, src, "-lm", "-o", binary], check=True)
    return binary
