"""Add two explicit terminal policies without changing the historical headers."""

from pathlib import Path
import argparse, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from surface.arrival.phase import cover


def replace(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new)


def header(s):
    s = replace(
        s, "    Taper\n} TailFilter;", "    Taper,\n    DMBounded,\n    DMHalfPixel\n} TailFilter;"
    )
    s = replace(
        s,
        "kind == ShortFinish || kind == Taper;",
        "kind == ShortFinish || kind == Taper || kind == DMBounded || kind == DMHalfPixel;",
    )
    key = "            double age = fmax(0., elapsed * 120.);\n            if ("
    return '#include "DMFinish.h"\n' + replace(
        s,
        key,
        """            double age = fmax(0., elapsed * 120.);
            if ((kind == DMBounded || kind == DMHalfPixel) &&
                dmFinish(d.distance, age, nominal, kind == DMBounded ? .4 : .5, &w)) {
                // Only this eligible terminal impulse gets the new duration.
            } else if (""",
    )


def build(folder, mode):
    assert mode in ("replay", "bounded", "half")
    plain = mode == "replay"
    if plain:
        folder.mkdir(parents=True)
        text = (ROOT / "src/Glide.h").read_text()
    else:
        cover.compile_owner(folder, "G")
        text = (folder / "Glide.h").read_text()
        p = folder / "Relay.h"
        p.write_text(
            p.read_text().replace("Taper", "DMBounded" if mode == "bounded" else "DMHalfPixel")
        )
        assert "DMBounded" in p.read_text() or "DMHalfPixel" in p.read_text()
    (folder / "Glide.h").write_text(header(text))
    shutil.copyfile(HERE / "DMFinish.h", folder / "DMFinish.h")
    flags = ["cc", "-O3", "-std=c11", "-Wall", "-Wextra", "-Werror", f"-I{folder}"]
    binary = folder / "replay"
    sources = (
        [HERE / "check.c", HERE / "replay.c"]
        if plain
        else [cover.HERE / "check.c", ROOT / "tests/arrival.c", folder / "replay.c"]
    )
    for source in sources:
        subprocess.run([*flags, source, "-lm", "-o", binary], check=True)
        if source.name != "replay.c":
            subprocess.run([binary], check=True, capture_output=True)
    return binary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("mode", choices=("replay", "bounded", "half"))
    a = p.parse_args()
    build(a.folder.resolve(), a.mode)
