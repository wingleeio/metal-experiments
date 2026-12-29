"""Timed scroll replay with local Core Animation and real Metal targets."""

from __future__ import annotations
import argparse, csv, gzip, json, os, platform, re, sys, subprocess
from tempfile import TemporaryDirectory
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from engine.entry.package import cover, schedule, trajectory
from engine.views.report import ordering, quality, direct, sha
from surface.arrival.images import digest

OUT = ROOT / "build/composed"
FILES = (
    "engine/composed/PLAN.md engine/composed/build.sh engine/composed/prepare.py engine/composed/collect.py "
    "engine/page/prepare.py engine/page/DMPagePaint.h engine/shared/DMDictionary.h "
    "surface/arrival/admission/test.m surface/arrival/admission/Admission.h surface/arrival/admission/schedule.py "
    "engine/entry/package.py engine/entry/build.py engine/entry/application.sh src/Pack.c src/scroll.dream "
    "surface/center/bench.m surface/relay/bench.patch surface/relay/paired/bench.patch lab/energy.m"
).split()
BUILT = "client.m bench.m scroll.metallib run energy ../tile/Renderer.m ../tile/libscroll.a".split()
ARMS = "SGCD"


def regenerate():
    with TemporaryDirectory() as d:
        where = Path(d) / "clock"
        _, original = schedule.tape(cover.compile_owner(where, "G"))
        points, tapes, _ = trajectory(where, original)
        for key in ("normal", "stress"):
            checksum = next(
                s.split()[0]
                for s in (HERE.parent / "copy/m5/COPY.sha256").read_text().splitlines()
                if s.endswith(f"  copy/{key}.tape")
            )
            assert digest(schedule.encode(tapes[key])) == checksum
        return points, tapes


def check_images(folder, tapes):
    poses = [(t / 120, q) for op, t, n, _, q, *_ in tapes["normal"] if not op and n]
    assert len(poses) == 1215
    ref = direct.readcsv(folder / "G.csv")
    for arm in ARMS:
        data = direct.readcsv(folder / (arm + ".csv"))
        stats = quality(data, ref, poses, 1531, 961)
        assert (
            stats["max_error"] <= 1 and stats["peak_px"] < 0.004 and stats["last"] == ref[-1]["sha256"]
        )
        if arm == "C":
            assert data == ref
        yield dict(arm=arm, **stats)


def collect(folder, mode):
    _, tapes = regenerate()
    folder.mkdir(parents=True)
    env = folder / "environment.json"
    meta = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        mode=mode,
        sources={n: sha(ROOT / n) for n in FILES},
        built={n: sha(OUT / n) for n in BUILT},
        inputs={k: digest(schedule.encode(v)) for k, v in tapes.items()},
        schedule=[],
        logs={},
        checks={},
    )

    def save():
        env.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")

    def call(arm, kind, phase, group):
        proc = subprocess.run(
            [OUT / "run", arm, str(phase), kind],
            env={**os.environ, "PAINT": arm, "MTL_DEBUG_LAYER": "1" if kind == "audit" else "0"},
            input=schedule.encode(tapes[group]),
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=150,
        )
        if proc.returncode:
            print(proc.stderr.decode(errors="replace")[-1800:], file=sys.stderr)
            proc.check_returncode()
        return proc

    for arm in ARMS:
        z = call(arm, "audit", 0, "normal")
        src = re.findall(r"^SOURCE (\w) (\d+) (\d+) (\d+)$", z.stderr.decode(), flags=re.M)
        assert len(src) == 1 and src[0][0] == arm, z.stderr[-500:]
        w, h, size = map(int, src[0][1:])
        p = folder / (arm + ".csv")
        p.write_bytes(z.stdout)
        meta["checks"][arm] = dict(
            width=w, height=h, storage=size, last=direct.readcsv(p)[-1]["sha256"], sha256=sha(p)
        )
        print(arm, w, h, size, flush=True)
        save()
    print(
        [(q["arm"], q["hash_differences"], q["peak_px"]) for q in check_images(folder, tapes)],
        flush=True,
    )
    if mode == "audit":
        return
    plan = list(ordering(ARMS))
    if mode == "probe":
        plan = [r for r in plan if r[0] == "stress" and r[1] == 1]
    meta["schedule"] = plan
    p = folder / "energy.csv"
    with p.open("xb") as f:
        proc = subprocess.Popen([OUT / "energy", "--residency"], stdout=f)
        try:
            for i, (g, n, phase, k) in enumerate(plan, 1):
                assert proc.poll() is None
                raw = call(k, "run", phase, g).stdout
                name = f"{g}-{n}-{k}"
                out = folder / (name + ".log.gz")
                out.write_bytes(gzip.compress(raw, mtime=0))
                meta["logs"][name] = sha(out)
                save()
                m = json.loads(raw.split(b"\n", 1)[0])
                assert m["arm"] == k and m["phase"] == phase and m["final"] == meta["checks"][k]["last"]
                print(
                    i,
                    name,
                    round(m["cpu_ms"], 1),
                    round(m["process_nj"] / 1e6, 1),
                    m["thermal"],
                    flush=True,
                )
        finally:
            proc.terminate()
            meta["status"] = proc.wait(timeout=15)
    meta["meter"] = sha(p)
    save()
    assert meta["status"] == 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("mode", nargs="?", choices=("audit", "probe", "time"), default="audit")
    args = cli.parse_args()
    collect(args.folder, args.mode)
