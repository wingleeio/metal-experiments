"""Price immediate input in a relocatable offscreen replay on Apple silicon."""

from __future__ import annotations
import argparse
import inspect
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.relay.paired import package as prior
from surface.relay.packets import ROOT, script
from surface.tile.search import sha, digest
from surface.arrival.cost import actions

HERE = Path(__file__).resolve().parent
EXTRA = [
    "lab/fixtures/continuous.csv",
    "surface/arrival/Arrival.h",
    "surface/arrival/Events.h",
    *("surface/arrival/cost/" + s for s in ("events.patch", "client.patch", "Delivery.h", "PLAN.md")),
]
SOURCES = list(dict.fromkeys([*prior.SOURCES, *EXTRA]))


def inputs():
    tapes = prior.inputs()
    return {k: tapes["J" if k == "R" else k] for k in "SBJR"}


def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def files(include_build=True):
    data = prior.files(include_build)
    data.update({s: (ROOT / s).read_bytes() for s in EXTRA})
    del data["input-H.txt"]
    data["input-R.txt"] = data["input-J.txt"]
    data["events.inc"] = "".join(
        "{" + ", ".join(map(str, r)) + "},\n" for r in script("continuous")
    ).encode("ascii")
    link = data["Check.command"].decode()
    link = replace_once(
        link,
        'patch -s -o "$out/bench.m" "$out/base.m" <"$src/paired/bench.patch"',
        '''cost=surface/arrival/cost
patch -s -o "$out/before.m" "$out/base.m" <"$src/paired/bench.patch"
patch -s -o "$out/bench.m" "$out/before.m" <"$cost/client.patch"
patch -s -o "$out/Events.h" surface/arrival/Events.h <"$cost/events.patch"
cp events.inc "$cost/Delivery.h" surface/arrival/Arrival.h "$out/"''',
    )
    data["Check.command"] = link.encode()
    launcher = replace_once(
        data["runcheck.py"].decode(),
        "                    m = json.loads(raw)",
        """                    m = json.loads(raw)
                    body, events = body.split(b"EVENTS\\n", 1)
                    receipts = folder / ("events-" + name + ".csv.gz")
                    receipts.write_bytes(gzip.compress(events, mtime=0))
                    m["event_sha256"] = sha(receipts)""",
    )
    data["runcheck.py"] = launcher.encode()
    suite = replace_once(data["suite.py"].decode(), 'ARMS = "SBHJ"', 'ARMS = "SBJR"')
    suite = replace_once(
        suite, 'H="First handoff", J="Earlier handoff"', 'J="Callback handoff", R="On receipt"'
    )
    suite = replace_once(
        suite,
        'assert not paired["stuck"] and not paired["reverse"]',
        'assert not paired["stuck"] and not paired["reverse"] and not paired["hash_differences"]',
    )
    start, end = suite.index("def mutations("), suite.index("def verify(")
    data["suite.py"] = (
        suite[:start] + inspect.getsource(actions.mutations) + "\n\n" + suite[end:]
    ).encode()
    return data


def build(folder):
    data = files()
    folder.mkdir(parents=True, exist_ok=False)
    for name, b in data.items():
        p = folder / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(b)
    (folder / "Check.command").chmod(0o755)
    manifest = folder / "KIT.sha256"
    manifest.write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(manifest), folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    build(parser.parse_args().folder.resolve())
