"""Price the G handoff with the original four-process bracket harness."""

import argparse, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival import clock
from surface.arrival.phase import cover
from surface.arrival.power import package as prior
from surface.relay.packets import ROOT
from surface.tile.search import sha, digest

HERE = Path(__file__).resolve().parent
SEED = 61370419
CALLBACK_INSTALLS = {1288}
HEADERS = ("Arrival.h", "Glide.h", "Relay.h", "Layer.h", "Events.h")
FILES = prior.FILES + tuple("build/paired/" + k for k in HEADERS)
EXTRA = [
    *(f"surface/arrival/phase/{k}.patch" for k in ("clock", "tie", "relay", "risk", "glide")),
    *(f"surface/arrival/guarded/{k}" for k in ("PLAN.md", "bench.patch", "client.patch")),
]


def guarded_tape(original, binary):
    samples = next(clock.evaluate([clock.timeline("continuous")], binary))
    line = {x["tick"]: x["R"] for x in samples}
    raw = original.decode().splitlines()
    output = [raw[0]]
    changes = []
    callbacks = set()
    early = set()
    for row in raw[1:]:
        _, q, t, ident, _, _, flags, hold, action = row.split()
        tick = int(t)
        a = line[tick]
        b = line.get(tick - 1, {})
        assert a["accepted"] == int(ident) and a["q"] == int(q) and not int(hold)
        curve = a["installs"] > b.get("installs", 0)
        receipt = a["early"] > b.get("early", 0)
        if receipt:
            assert curve and not a["call"]
            early.add(tick)
        elif curve:
            assert a["call"]
            callbacks.add(tick)
        expected = 2 if curve else int(a["call"] or not int(flags) & 1)
        if int(action) != expected:
            changes.append(tick)
        output.append(row.rsplit(" ", 1)[0] + " " + str(expected))
    assert len(early) == 25 and callbacks == CALLBACK_INSTALLS and changes == list(range(1288, 1293))
    return ("\n".join(output) + "\n").encode()


def verify_sources(source):
    with TemporaryDirectory() as d:
        b = Path(d)
        owner = b / "G"
        cover.compile_owner(owner, "G")

        def change(name, path, delta):
            prior.cost.prior.modify(b / name, path, delta)
            return b / name

        switch = ROOT / "surface/switch/client.m"
        balanced = change("balanced.m", switch, ROOT / "surface/balance/client.patch")
        client = change("base_client.m", balanced, prior.HERE / "client.patch")
        first = change("first.m", ROOT / "surface/center/bench.m", ROOT / "surface/relay/bench.patch")
        second = change("second.m", first, ROOT / "surface/relay/paired/bench.patch")
        bench = change("base_bench.m", second, prior.cost.HERE / "client.patch")
        for key, old in (("client", client), ("bench", bench)):
            new = change(key + ".m", old, HERE / (key + ".patch"))
            assert sha(new) == source["build/paired/" + key + ".m"]
        events = change("Events.h", ROOT / "surface/arrival/Events.h", prior.cost.HERE / "events.patch")
        for name in HEADERS:
            p = (
                events
                if name == "Events.h"
                else ROOT / "surface/relay/Layer.h"
                if name == "Layer.h"
                else owner / name
            )
            assert sha(p) == source["build/paired/" + name], name


def files(include_build=True):
    data = prior.files(include_build)
    for k in EXTRA:
        data[k] = (ROOT / k).read_bytes()
    with TemporaryDirectory() as tmp:
        binary = cover.compile_owner(Path(tmp) / "G", "G")
        data["input-R.txt"] = guarded_tape(data["input-R.txt"], binary)
    change = prior.cost.replace_once
    protocol = change(data["protocol.py"].decode(), str(prior.SEED), str(SEED))
    protocol = change(protocol, repr(prior.FILES), repr(FILES))
    data["protocol.py"] = protocol.encode()
    link = data["Check.command"].decode()
    link = change(
        link,
        'cp "$src/Layer.h" build/tile/scroll.metallib "$out/"',
        '''cp "$src/Layer.h" build/tile/scroll.metallib "$out/"
guard=surface/arrival/guarded
phase=surface/arrival/phase
mv "$out/bench.m" "$out/regular.m"
patch -s -o "$out/bench.m" "$out/regular.m" <"$guard/bench.patch"
mv "$out/Relay.h" "$out/regular.h"
patch -s -o "$out/delay.h" "$out/regular.h" <"$phase/relay.patch"
patch -s -o "$out/Relay.h" "$out/delay.h" <"$phase/risk.patch"
patch -s -o "$out/Glide.h" src/Glide.h <"$phase/glide.patch"
patch -s -o "$out/phase.h" surface/arrival/Arrival.h <"$phase/clock.patch"
patch -s -o "$out/Arrival.h" "$out/phase.h" <"$phase/tie.patch"''',
    )
    link = change(
        link,
        'patch -s -o "$out/client.m" "$out/balanced.m" <surface/arrival/power/client.patch',
        '''patch -s -o "$out/standard.m" "$out/balanced.m" <surface/arrival/power/client.patch
patch -s -o "$out/client.m" "$out/standard.m" <"$guard/client.patch"''',
    )
    data["Check.command"] = link.encode()
    return data


def build(dest):
    data = files()
    dest.mkdir(parents=True, exist_ok=False)
    for k, v in data.items():
        p = dest / k
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(v)
    (dest / "Check.command").chmod(0o755)
    (dest / "KIT.sha256").write_text("".join(f"{digest(data[k])}  {k}\n" for k in sorted(data)))
    print(sha(dest / "KIT.sha256"), dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    build(p.parse_args().folder.resolve())
