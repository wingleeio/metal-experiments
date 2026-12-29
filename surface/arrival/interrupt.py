"""Replace a scheduled curve before its first sample and interrupt it in flight."""

from __future__ import annotations
import argparse, sys, json
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from surface.arrival import clock, images
from surface.arrival.images import sha, digest, save, run
from surface.relay.packets import ONE, CYCLE


def script():
    ops = []
    ident = 0
    targets = []
    for j in range(16):
        start = j * 42 + 4
        sign = 1 if j % 2 == 0 else -1
        origin = (-sign * ONE // 2) % CYCLE
        step = start + 15
        kind = j // 2
        replacement = kind in (5, 6, 7)
        stop = step + (0, 1, 2, 3, 4, 4, 4, 4)[kind]
        for tick in range(start, start + 42):

            def add(lead, q, flags):
                nonlocal ident
                ident += 1
                now = tick * clock.TICK - lead * 120
                ops.append((1, now, ident, now // 120, q % CYCLE, flags))

            if tick == start:
                add(4000, origin, 10)
            # Two delivered samples with no additional travel provide
            # the same timing information as two ordinary link turns.
            if tick == start + 1 or tick == start + 2:
                add(4000, origin, 3)
            if tick == step:
                add(5800, origin + sign * 2 * ONE, 7 if not replacement else 3)
                if replacement:
                    add(400 if kind == 7 else 2400, origin + sign * (ONE if kind == 5 else -ONE), 7)
            if tick == stop:
                target = (origin - sign * 7 * ONE) % CYCLE
                targets.append((step, stop, target))
                add(1500, target, 10)
            ops.append((0, tick, 0, 0, 0, 0))
    return ops, targets


def exercise(binary):
    ops, targets = script()
    s = next(clock.evaluate([ops], binary))
    assert s[-1]["R"]["early"] >= len(targets)
    for x in s:
        assert x["J"]["q"] == x["R"]["q"] and x["J"]["pending"] == x["R"]["pending"], x
    for step, stop, q in targets:
        seq = [r for r in s if stop <= r["tick"] < step + 26]
        assert len(seq) >= 21
        assert all(r["R"]["q"] == q and not r["R"]["pending"] and not r["R"]["animated"] for r in seq)
        first = next(i for i, row in enumerate(s) if row["tick"] == step)
        assert s[first]["R"]["early"] > s[first - 1]["R"]["early"]
    return s


def check(folder, collect=False):
    if not __debug__:
        raise RuntimeError("Use assertions")
    if collect:
        folder.mkdir(parents=True, exist_ok=False)
    source = folder / "environment.json"
    with TemporaryDirectory() as tmp:
        rows = exercise(clock.compile_native(Path(tmp)))
    meta = dict(
        input=digest(images.encode(script()[0])),
        source=sha(Path(__file__)),
        images={},
        receipt_updates=rows[-1]["R"]["early"],
    )
    if collect:
        meta["client"] = sha(images.OUT / "client")
    else:
        meta["client"] = json.loads((clock.HERE / "data/environment.json").read_text())["source"][
            "build/arrival/client"
        ]
    for scale in (1, 2):
        for arm in clock.ARMS:
            label = f"{scale}-{arm}"
            pics, signature = images.run_one(
                folder / label, arm, scale, images.encode(script()[0]), collect
            )
            if arm == "J":
                ref = pics
            q = run.bands.quality(
                pics, ref, [(s["tick"] / 120.0, s[arm]["q"]) for s in rows], 1531, 961
            )
            assert q["max_error"] <= 1 and not q["hash_differences"], label
            meta["images"][label] = dict(**q, sha256=signature)
    if collect:
        save(source, meta)
    else:
        assert json.loads(source.read_text()) == meta
    print(len(rows) * 4, "images,", meta["receipt_updates"], "event-time updates on each revised run")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path, default=clock.HERE / "interrupt")
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    check(a.folder, a.collect)
