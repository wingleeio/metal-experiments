"""Verify speculative writes, retirements, actual consumption and full-motion costs."""

from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.batch import package
from engine.batch.package import HERE, ARMS
from engine.candidate import report as control
from engine.views import report
from surface.arrival.admission import schedule
from surface.arrival.direct import host
from surface.tile.search import sha
from surface.bands.run import quality

PAIRS = ("QP", "QB", "FQ", "FP", "FB", "PB")
DEPTH = dict(F=0, Q=0, P=1, B=2)


def trajectory(base, original, kit=package):
    d = base.parent / kit.HERE.name
    points, tapes = package.control.regenerate(d, original)
    blobs = kit.payload(d, tapes)
    for name in ("Glide.h", "Relay.h"):
        (base / name).write_bytes(blobs[kit.HERE.name + "/" + name])
    return points, tapes, blobs


def images(folder, m, tapes, reference, arms=ARMS, depth=DEPTH, origins=705):
    baseline = report.direct.readcsv(folder / "F.csv")
    seq = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(seq) == 1215 and sum(q % 65536 == 0 for _, q in seq) == origins
    checks = m["checks"]
    assert set(checks) == set(arms)
    size = 0
    for k in arms:
        p = folder / (k + ".csv")
        v = checks[k]
        ref = "F" if k == "F" else "Q"
        assert v["arm"] == k and v["origins"] == 3072 and v["passed"]
        assert sha(p) == v["sha256"] == checks[ref]["sha256"]
        assert v["width"] == 1531 and v["height"] == (3074 if k == "F" else 4032)
        assert v["last"] == checks["F"]["last"] and v["storage"] >= 4 * v["height"] * 1531
        if reference is not None:
            assert sha(reference / (ref + ".csv")) == sha(p)
        info = host.summary(p.read_bytes(), (folder / "F.csv").read_bytes())
        assert all(info[n] == v[n] for n in info)
        q = quality(report.direct.readcsv(p), baseline, seq, 1531, 961)
        assert q["max_error"] <= 1 and q["peak_px"] < 0.004 and not q["extra"]
        if depth[k] == 1:
            size = v["storage"] - checks["Q"]["storage"]
            assert size >= 1531 * 961 * 4
        if k != "F":
            assert v["storage"] == checks["Q"]["storage"] + size * depth[k]
        yield dict(arm=k, origins=3072, storage=v["storage"], **q)


def expected(tapes, autonomous=False, owner=None):
    # A separate prefix-only replay advances the owner without any look at
    # the next event. Reproduce both predictions even for skipped requests.
    with TemporaryDirectory() as d:
        tmp = Path(d)
        base = tmp / "owner"
        exe = tmp / "replay"
        binary = owner(base) if owner else package.control.build.build(base, "bounded")
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O3",
                f"-I{base}",
                HERE / "forecast.c",
                "-lm",
                "-o",
                exe,
            ],
            check=True,
        )
        streams = {}
        for name, tape in tapes.items():
            raw = subprocess.check_output([exe], input=schedule.encode(tape))
            rows = [tuple(map(int, line.split())) for line in raw.splitlines()]
            streams[name] = {t: (a, b) for t, a, b in rows}
            assert len(streams[name]) == len(rows) == sum(not r[0] for r in tape)
        assert streams["normal"] == streams["stress"]
        result = streams["normal"]
        if autonomous:
            from surface.arrival import clock

            policy = next(clock.evaluate([clock.timeline("continuous")], binary))
            assert set(result) == {r["tick"] for r in policy}
            for r in policy:
                if not r["R"]["animated"]:
                    result[r["tick"]] = (0, 0)
        return result


def price(folder, m, tapes, depth=DEPTH, autonomous=False, owner=None):
    forecasts = expected(tapes, autonomous, owner)
    totals = []
    for group, block, phase, arm in m["schedule"]:
        key = f"{group}-{block}-{arm}"
        log = folder / (key + ".log.gz")
        assert sha(log) == m["logs"][key]
        meta, rows, _ = report.base.read(log)
        assert phase == meta["phase"] and arm == meta["arm"]
        last = None
        offered = used = writes = blocked = discarded = 0
        hits = [0, 0]
        for row in rows:
            t = int(row["tick"])
            lane = int(row["lane"])
            assert 0 <= lane <= depth[arm] and lane == row["lane"]
            made = (row["prepare1"], row["prepare2"])
            ordinary = bool(row["end"])
            assert not (lane and ordinary)
            poses = forecasts[t]
            assert made == tuple(poses[i] if ordinary and i < depth[arm] else 0 for i in range(2))
            if lane:
                assert last and t == last["tick"] + lane
                assert last["accepted"] == row["accepted"] and last["prepare" + str(lane)] == row["q16"]
                assert row["q16"] % 65536 and last["end"] and last["end"] <= row["decision"] + 3.0e-9
                if row["code"]:
                    assert row["code"] == 1
                    blocked += 1
                else:
                    assert row["slot"] == 2 and not row["start"]
                    used += 1
                    hits[lane - 1] += 1
            if ordinary:
                writes += 1
                offered += sum(x != 0 for x in made)
                last = row
        assert used + blocked <= offered <= depth[arm] * writes
        discarded = offered - used
        totals.append(
            dict(
                scenario=group,
                block=block,
                arm=arm,
                commands=writes,
                extra=offered,
                accepted=used,
                first=hits[0],
                second=hits[1],
                expired_hits=blocked,
                unused=discarded,
                total_writes=writes + offered,
            )
        )
    return dict(previews=totals)


if __name__ == "__main__":
    report.cli(
        HERE,
        kit=package,
        verify_images=images,
        trajectory=trajectory,
        readers="QPB",
        writers="QPB",
        pairs=PAIRS,
        extra=control.score,
        reference_root=HERE.parent / "candidate",
        preview="PB",
        check_preview=price,
    )
