"""Prepare the individually timed event kit with the selected compact page."""

from __future__ import annotations
import argparse, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.cost import package
from surface.arrival.cost.package import replace_once
from surface.tile.search import sha, digest
from surface.relay.packets import ROOT

HERE = Path(__file__).resolve().parent
EXTRA = ["surface/arrival/narrow/" + s for s in ("PLAN.md", "Narrow.h", "timing.patch")]


def files(tag, include_build=True):
    assert len(tag) == 3 and tag[0] in "24" and tag[1] in "123" and tag[2] in "cs"
    data = package.files(include_build)
    data.update({s: (ROOT / s).read_bytes() for s in EXTRA})
    selection = f"enum {{ SelectedCount = {tag[0]}, SelectedParts = {tag[1]}, SelectedStretch = {int(tag[2] == 'c')} }};\n"
    data["Selection.h"] = selection.encode()
    data["layout.txt"] = (tag + "\n").encode()
    data["input-N.txt"] = data.pop("input-J.txt")
    assert data["input-N.txt"] == data["input-R.txt"]
    command = replace_once(
        data["Check.command"].decode(),
        'patch -s -o "$out/bench.m" "$out/before.m" <"$cost/client.patch"',
        '''narrow=surface/arrival/narrow
patch -s -o "$out/delivery.m" "$out/before.m" <"$cost/client.patch"
patch -s -o "$out/bench.m" "$out/delivery.m" <"$narrow/timing.patch"
cp Selection.h "$narrow/Narrow.h" "$out/"''',
    )
    data["Check.command"] = command.encode()
    suite = replace_once(data["suite.py"].decode(), 'ARMS = "SBJR"', 'ARMS = "SBRN"')
    suite = replace_once(
        suite, 'J="Callback handoff", R="On receipt"', 'R="On receipt", N="Compact on receipt"'
    )
    suite = replace_once(suite, "strip(), 1531, 0))", 'strip(), 1531, 4 if k=="N" else 0))')
    suite = replace_once(
        suite,
        '            assert m["columns"] == 1531 and not m["regions"]',
        f"""            if k=="N":
                assert m["columns"] < 1531 and m["regions"]=={tag[0]}
            else:
                assert m["columns"] == 1531 and not m["regions"]""",
    )
    suite = replace_once(
        suite, 'and not paired["hash_differences"]', 'and (k=="N" or not paired["hash_differences"])'
    )
    # Interpret the actions in N as R. No other change to delivery, the
    # sampled follow-up checks, deadlines or power calculations.
    suite = replace_once(
        suite, '    name = f"{k}-{block}"', '    name = f"{k}-{block}"\n    if k=="N": k="R"'
    )
    data["suite.py"] = suite.encode()
    return data


def build(folder, tag):
    data = files(tag)
    folder.mkdir(parents=True, exist_ok=False)
    for name, b in data.items():
        p = folder / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    (folder / "Check.command").chmod(0o755)
    manifest = folder / "KIT.sha256"
    manifest.write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(manifest), tag, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "tag", help="A layout that passed the sweep and movement checks on this device."
    )
    args = parser.parse_args()
    build(args.folder.resolve(), args.tag)
