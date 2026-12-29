"""Measure the two lanes in a built private-draw kit. Never opens a window."""

from __future__ import annotations
import argparse, csv, gzip, hashlib, io, json, os, platform, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from engine.contact.stalls import stalls

SOURCES = ("build.sh", "Run.m", "DMWindow.h", "PLAN.md", "collect.py", "../contact/stalls.py")
BUILDS = ("run", "energy", "Client.h", "direct.metallib", "scroll.metallib")
ARMS = "ABEW"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def plan():
    orders = ("ABWE", "BEAW", "EWBA", "WAEB")
    assert all(set(column) == set(ARMS) for column in zip(*orders))
    for j in range(8):
        for arm in orders[j // 2][:: -1 if j % 2 else 1]:
            yield ["normal", j + 1, j, arm]
    for j, order in enumerate(orders):
        for arm in order:
            yield ["stall", j + 1, 2 * j + 1, arm]


def encode(rows):
    return "".join(" ".join(map(str, row)) + "\n" for row in rows).encode()


def inputs(output):
    raw = (output / "normal.tape").read_bytes()
    normal = [tuple(map(int, row.split())) for row in raw.splitlines()]
    assert raw == encode(normal)
    return dict(normal=normal, stall=stalls(normal))


def collect(kit, output, reference, audit_only):
    kit = kit.resolve()
    subprocess.run([HERE / "build.sh", kit], check=True)
    for f in ("KIT.sha256", "CONSUME.sha256"):
        assert sha(kit / f) == sha(reference / f)
    output.mkdir(parents=True)
    (output / "normal.tape").write_bytes((kit / "consume/normal.tape").read_bytes())
    tapes = inputs(output)
    built = kit / "build/lane"
    meta = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        schedule=list(plan()),
        sources={n: sha(HERE / n) for n in SOURCES},
        built={n: sha(built / n) for n in BUILDS},
        manifests={f: sha(kit / f) for f in ("KIT.sha256", "CONSUME.sha256")},
        images={},
        logs={},
    )
    assert meta["machine"] == json.loads((reference / "environment.json").read_text())["machine"]

    def save():
        (output / "environment.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")

    def run(arm, mode, phase, scenario):
        return subprocess.check_output(
            [built / "run", arm, str(phase), mode],
            cwd=kit,
            input=encode(tapes[scenario]),
            env={**os.environ, "MTL_DEBUG_LAYER": "1" if mode == "audit" else "0"},
            timeout=150,
        )

    reference_bytes = (reference / "P.csv").read_bytes()
    for k in ARMS:
        data = run(k, "audit", 0, "normal")
        dest = output / (k + ".csv")
        dest.write_bytes(data)
        if k != "E":
            assert data == reference_bytes, k
        else:
            trial = list(csv.DictReader(io.StringIO(data.decode())))
            assert len(trial) == 1455
            assert all(int(r["max_error"]) <= 1 for r in trial)
        meta["images"][k] = sha(dest)
        save()
        print("Validated", k, len(data.splitlines()) - 1, flush=True)
    # The early writer also has 240 extra positions. Require all original
    # dates to match the private GPU reference, even in image-only mode.
    from engine.lane.report import images

    images(output, meta, tapes["normal"], reference)
    if audit_only:
        return
    power = output / "energy.csv"
    with power.open("xb") as f:
        meter = subprocess.Popen([built / "energy", "--residency"], stdout=f)
        try:
            for n, (name, b, phase, arm) in enumerate(plan(), 1):
                assert meter.poll() is None
                data = run(arm, "run", phase, name)
                key = f"{name}-{b}-{arm}"
                dest = output / (key + ".log.gz")
                dest.write_bytes(gzip.compress(data, mtime=0))
                meta["logs"][key] = sha(dest)
                m = json.loads(data.split(b"\n", 1)[0])
                assert m["arm"] == arm and m["phase"] == phase
                print(
                    n,
                    key,
                    m["attempts"],
                    round(m["cpu_ms"], 2),
                    round(m["process_nj"] / 1e6, 2),
                    m["thermal"],
                    flush=True,
                )
                save()
        finally:
            meter.terminate()
            meta["status"] = meter.wait(timeout=10)
    assert meta["status"] == 0
    meta["meter"] = sha(power)
    save()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("kit", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--reference", type=Path, default=HERE.parent / "consume" / "m5")
    cli.add_argument("--audit-only", action="store_true")
    a = cli.parse_args()
    collect(a.kit, a.output, a.reference, a.audit_only)
