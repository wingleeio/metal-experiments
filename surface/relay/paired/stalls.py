"""Count changes on the same compositor grid as the original delay checks."""

from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.relay.paired import package
from surface.relay import packets, run, stress
from surface.relay.packets import HERE, ROOT, encode
from surface.center.report import checked_sources, write_table
from surface.tile.search import sha, save

BASE = HERE / "stalls"
FILES = [
    *stress.FILES,
    "surface/relay/stalls/environment.json",
    "surface/relay/OVERLAP.md",
    *(
        "surface/relay/paired/" + k
        for k in ("overlap.patch", "bench.patch", "replay.patch", "package.py", "stalls.py")
    ),
]


def counters(name, arm, samples, pics, origin):
    rows = []
    key = arm if arm != "J" else "H"
    assert len(samples) == len(pics)
    for i, (r, image) in enumerate(zip(samples, pics)):
        if not i or not r["blocked"]:
            continue
        before = samples[i - 1]
        cur = r[key]
        q, prev = cur["q"], before[key]["q"]
        wanted = r["reference"] != before["reference"]
        assert int(image["q16"]) == q and not cur["keys"]

        def projected(pic):
            return (int(pic["q16"]) >> 16) + int(pic["numerator"]) / int(pic["denominator"])

        y = projected(image)
        distance = stress.displacement(y, projected(pics[i - 1]))
        expected = stress.displacement(r["reference"] / 65536, before["reference"] / 65536)
        changed = image["sha256"] != pics[i - 1]["sha256"]
        moved = bool(q != prev and changed and distance * expected > 0)
        rows.append(
            dict(
                label=name,
                arm=arm,
                tick=r["tick"],
                received=int(cur["seen"] == r["idx"]),
                wanted=int(wanted),
                target_q16=r["reference"],
                q16=q,
                hash_change=int(changed),
                q_change=int(q != prev),
                motion=int(moved),
                exact=int(q == r["reference"]),
                same_image=int(image["sha256"] == origin[r["tick"]]),
                step_px=distance,
                error_px=abs(stress.displacement(y, r["reference"] / 65536)),
            )
        )
    return rows


def check(folder, binpath=None):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    collect = binpath is not None
    env = folder / "environment.json"
    if collect:
        binpath = binpath.resolve()
        folder.mkdir(parents=True, exist_ok=False)
        assert (binpath / "build/paired/test").exists()
        run.TEST = binpath / "build/paired/test"
        meta = dict(
            source={k: sha(ROOT / k) for k in FILES},
            kit=sha(binpath / "KIT.sha256"),
            client=sha(run.TEST),
        )
    else:
        meta = json.loads(env.read_text())
        checked_sources(meta["source"], FILES)
    old = json.loads((BASE / "environment.json").read_text())["images"]
    control = packets.selected()
    with package.overlap():
        earlier = packets.selected()
        phases = stress.phases()
    summary = []
    endpoints = []
    images = {}
    series = []
    origins = {}
    for tag, grid in earlier.items():
        samples = grid if tag == "interrupt" else packets.active(grid)
        manual = control[tag] if tag == "interrupt" else packets.active(control[tag])
        assert [r["packet"] for r in samples] == [r["packet"] for r in manual]
        assert all(
            a["B"] == b["B"] and a["reference"] == b["reference"] for a, b in zip(samples, manual)
        )
        tape = packets.tape(samples, "H")
        for scale in (1, 2) if tag == "interrupt" else (2,):
            name = tag if tag != "interrupt" else tag + f"-{scale}"
            refs = {}
            for k in "BH":
                path = BASE / f"{name}-{k}.images.csv"
                assert old[name][k]["sha256"] == sha(path)
                refs[k] = run.driver.read(path)
            data, extra = run.extract(folder, name + "-", "J", tape, collect, scale)
            fixed = tag.endswith("-0") or tag == "interrupt"
            qual = run.bands.quality(
                data, refs["B"] if fixed else data, packets.simple(tape)[1], 1531, 961
            )
            assert qual["max_error"] <= 1
            assert extra["bytes"] == old[name]["B"]["bytes"]
            images[name] = dict(**qual, **extra)
            if fixed:
                assert not qual["hash_differences"]
                # A change after a long hold may require the last unchanged
                # pose. Carry the latest composed image through idle dates.
                curve = {r["tick"]: p["sha256"] for r, p in zip(samples, refs["B"])}
                full = {}
                for r in grid:
                    t = r["tick"]
                    full[t] = curve[t] if t in curve else full[t - 1]
                origins[tag.split("-")[0]] = full
            base = origins[tag.split("-")[0]]
            for k in "BHJ":
                steps = manual if k != "J" else samples
                pics = refs[k] if k != "J" else data
                series.extend(counters(name, k, steps, pics, base))
            result = stress.stats(name, "H", samples, data)
            summary.append(dict(result, arm="J"))
            endpoints.extend(dict(r, arm="J") for r in stress.endpoints(name, "H", samples, data))
            if collect:
                print(
                    name,
                    len(samples),
                    result["known_holds"],
                    result["known_exact"],
                    qual["peak_px"],
                    flush=True,
                )
    if collect:
        save(env, dict(**meta, images=images))
    else:
        assert meta["images"] == images
    tables = {
        "phases.csv": phases,
        "endpoints.csv": endpoints,
        "stress.csv": summary,
        "blocked.csv": series,
    }
    with TemporaryDirectory() as d:
        for name, rows in tables.items():
            p = Path(d) / name
            write_table(p, rows)
            if collect:
                (folder / name).write_bytes(p.read_bytes())
            else:
                assert (folder / name).read_bytes() == p.read_bytes()
    print(sum(r["frames"] for r in summary), "images", len(series), "gated samples")
    for arm in "BHJ":
        for key in ("known", "new", "overlap"):
            part = [
                r
                for r in series
                if r["arm"] == arm
                and r["wanted"]
                and (
                    key == "overlap"
                    if r["label"].endswith("overlap")
                    else key == ("known" if r["received"] else "new")
                )
            ]
            print(
                arm,
                key,
                len(part),
                sum(r["motion"] for r in part),
                "moving",
                sum(r["same_image"] for r in part),
                "exact bytes",
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=package.HERE / "stalls")
    p.add_argument(
        "--kit",
        type=Path,
        help="Collect with an already linked, verified kit on the same machine as the first study.",
    )
    args = p.parse_args()
    check(args.folder, args.kit)
