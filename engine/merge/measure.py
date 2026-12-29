"""Verify every adaptive decision, including the timer when no new input arrived."""

from __future__ import annotations
import argparse, gzip, json, os, platform, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from engine.lane import report as base, collect as prior
from engine.lane.collect import inputs, encode, sha

ARMS = "MBEW"
FILES = (
    "PLAN.md",
    "prepare.py",
    "DMRate.h",
    "build.sh",
    "measure.py",
    "../lane/Run.m",
    "../lane/DMWindow.h",
    "../lane/collect.py",
    "../contact/stalls.py",
)
BUILT = (*prior.BUILDS, "Run.m")


def plan():
    for name, b, phase, k in prior.plan():
        yield [name, b, phase, "M" if k == "A" else k]


def policy(tape, events=None, zero=0):
    # Independent reconstruction from receipt times and source stamps.
    # A pending contact with no successor before cutoff must be sent.
    high = 0
    prev = None
    pending = None
    choices = []
    count = 0
    for op, t, i, e, q, flags, delay, held in tape:
        if not op:
            if i:
                if pending is not None:
                    assert pending[0] == t
                    choices.append((*pending[:3], 1))
                    pending = None
                if prev is None:
                    choices.append((t, e, q, 0))
            continue
        arrival = t / 120e6
        if pending and pending[3] <= arrival:
            choices.append((*pending[:3], 1))
            pending = None
        if flags & 1:
            prev = None
            high = 0
            continue
        tick = (t + 999999) // 1000000
        cutoff = tick / 120 - 0.001
        now = arrival if events is None else events[i - 1]["end"] - zero
        source = e * 1e-6
        dt = source - prev if prev is not None else 0
        prev = source
        high = 0 if flags & 8 or not (0 < dt < 0.75 / 120) else min(2, high + 1)
        count += 1
        if high == 2 and dt < cutoff - now:
            pending = tick, i, q, cutoff
        else:
            pending = None
            choices.append((tick, i, q, 2))
    assert not pending and count == 796
    return choices


def check_images(p, m, tape, ref):
    base.images(p, m, tape, ref, arms="BEW")
    assert sha(p / "M.csv") == m["images"]["M"]
    points = base.read((p / "M.csv").read_text())
    old = base.read((ref / "P.csv").read_text())
    dates, packets, offers = base.prepare(tape)
    full = {(t, e, q): r for (t, e, q, _), r in zip(dates, old)}
    choice = policy(tape)
    assert len(choice) == len(points) and 1215 <= len(choice) <= 1455
    assert set(full) <= {a[:3] for a in choice}
    for i, (a, r) in enumerate(zip(choice, points)):
        assert int(r["i"]) == i and a[2] == int(r["q16"])
        if a[:3] in full:
            refrow = full[a[:3]]
            assert dict(r, i=refrow["i"]) == refrow
        else:
            assert not int(r["different"]) and not int(r["q16"]) % 65536


def collect(
    kit,
    p,
    ref,
    audit,
    *,
    here=HERE,
    files=FILES,
    family="consume",
    arms=ARMS,
    plan=plan,
    validate=check_images,
):
    manifests = ("KIT.sha256", family.upper() + ".sha256")
    kit = kit.resolve()
    for f in manifests:
        assert sha(kit / f) == sha(ref / f)
    subprocess.run([here / "build.sh", kit], check=True)
    p.mkdir(parents=True)
    (p / "normal.tape").write_bytes((kit / family / "normal.tape").read_bytes())
    tapes = inputs(p)
    built = kit / "build" / here.name
    m = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        sources={f: sha(here / f) for f in files},
        built={n: sha(built / n) for n in BUILT},
        images={},
        logs={},
        schedule=list(plan()),
        manifests={f: sha(kit / f) for f in manifests},
    )
    assert m["machine"] == json.loads((ref / "environment.json").read_text())["machine"]

    def save():
        (p / "environment.json").write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")

    def run(k, mode, phase, name):
        return subprocess.check_output(
            [built / "run", k, str(phase), mode],
            cwd=kit,
            env={**os.environ, "MTL_DEBUG_LAYER": "1" if mode == "audit" else "0"},
            input=encode(tapes[name]),
            timeout=150,
        )

    for k in arms:
        data = run(k, "audit", 0, "normal")
        out = p / (k + ".csv")
        out.write_bytes(data)
        m["images"][k] = sha(out)
        save()
        print("Validated", k, len(data.splitlines()) - 1, flush=True)
    validate(p, m, tapes["normal"], ref)
    if audit:
        return
    path = p / "energy.csv"
    with path.open("xb") as f:
        meter = subprocess.Popen([built / "energy", "--residency"], stdout=f)
        try:
            for i, (name, b, phase, k) in enumerate(plan(), 1):
                assert meter.poll() is None
                data = run(k, "run", phase, name)
                tag = f"{name}-{b}-{k}"
                out = p / (tag + ".log.gz")
                out.write_bytes(gzip.compress(data, mtime=0))
                m["logs"][tag] = sha(out)
                save()
                row = json.loads(data.split(b"\n", 1)[0])
                print(
                    i,
                    tag,
                    row["attempts"],
                    round(row["cpu_ms"], 2),
                    round(row["process_nj"] / 1e6, 2),
                    row["thermal"],
                    flush=True,
                )
        finally:
            meter.terminate()
            m["status"] = meter.wait(timeout=15)
    m["meter"] = sha(path)
    save()
    assert m["status"] == 0


def bundle(
    p, ref, *, here=HERE, files=FILES, family="consume", arms=ARMS, plan=plan, validate=check_images
):
    manifests = ("KIT.sha256", family.upper() + ".sha256")
    m = json.loads((p / "environment.json").read_text())
    assert m["status"] == 0 and m["schedule"] == list(plan()) and len(m["logs"]) == 48
    assert m["sources"] == {n: sha(here / n) for n in files}
    assert set(m["built"]) == set(BUILT) and all(
        len(bytes.fromhex(v)) == 32 for v in m["built"].values()
    )
    assert m["manifests"] == {f: sha(ref / f) for f in manifests}
    assert m["machine"] == json.loads((ref / "environment.json").read_text())["machine"]
    assert sha(p / "normal.tape") == next(
        line.split()[0]
        for line in (ref / manifests[1]).read_text().splitlines()
        if line.endswith("  " + family + "/normal.tape")
    )
    assert m["meter"] == sha(p / "energy.csv") and set(m["images"]) == set(arms)
    tapes = inputs(p)
    validate(p, m, tapes["normal"], ref)
    samples = base.meter(p)
    return m, tapes, samples


def verify(p, ref, write):
    m, tapes, samples = bundle(p, ref)
    records = []
    late = []
    stalls = []
    decisions = []
    prev = 0.0
    for name, b, phase, k in plan():
        tag = f"{name}-{b}-{k}"
        f = p / (tag + ".log.gz")
        assert m["logs"][tag] == sha(f)
        with gzip.open(f, "rt") as stream:
            meta = json.loads(stream.readline())
            assert prev < meta["start"]
            prev = meta["end"]
            if k == "M":
                raw = stream.read()
                writes = base.numeric(raw.split("CALLBACKS\n")[0])
                e = base.numeric(raw.split("EVENTS\n")[1])
                expected = policy(tapes[name], e, meta["zero"])
                assert expected == [(w["tick"], w["packet"], w["q"], w["source"]) for w in writes]
                decisions.append(
                    dict(
                        scenario=name,
                        block=b,
                        offered=len(expected) - 659,
                        suppressed=1455 - len(expected),
                        immediate=sum(x[-1] == 2 for x in expected),
                        timer=sum(x[-1] == 1 for x in expected),
                    )
                )
        r = base.check_log(
            f, dict(scenario=name, block=b, arm=k), phase, tapes[name], samples, late, stalls
        )
        records.append({key: round(v, 6) if isinstance(v, float) else v for key, v in r.items()})
    assert len(stalls) == 22 * 16 and len(decisions) == 12
    base.output(p / "decisions.csv", decisions, write)
    base.summarize(p, records, stalls, late, write, ARMS, ("BM", "EM", "WM", "BE", "BW", "EW"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collect", type=Path)
    cli.add_argument("--reference", type=Path, default=HERE.parent / "consume" / "m5")
    cli.add_argument("--audit-only", action="store_true")
    cli.add_argument("output", nargs="?", type=Path, default=HERE / "m5")
    a = cli.parse_args()
    if a.collect:
        collect(a.collect, a.output, a.reference, a.audit_only)
    if not a.audit_only:
        verify(a.output, a.reference, bool(a.collect))
