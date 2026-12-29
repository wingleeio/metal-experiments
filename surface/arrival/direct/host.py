"""Run the portable offscreen comparison. No UI, links, display capture or network."""

from __future__ import annotations
import argparse, csv, gzip, hashlib, io, json, os, platform, re, subprocess
from pathlib import Path

ARMS = "NFXD"
NU = 1215
OUT = Path("build/direct")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ordering():
    orders = ("NFDX", "FXND", "XDFN", "DNXF")
    assert all(set(t) == set(ARMS) for t in zip(*orders))
    for i in range(8):
        seq = orders[i // 2]
        for k in seq if i % 2 == 0 else seq[::-1]:
            yield "normal", i + 1, i, k
    for i, seq in enumerate(orders):
        for k in seq:
            yield "stress", i + 1, i * 2 + 1, k


def call(k, mode, tape, phase=0):
    return subprocess.run(
        [OUT / "run", k, str(phase), mode],
        env={**os.environ, "MTL_DEBUG_LAYER": "0" if mode == "run" else "1"},
        input=tape,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=True,
    )


def geometry(e):
    m = re.findall(r"^layout ([NFXD]) (\d+) (\d+) (\d+)$", e.decode(), re.M)
    assert len(m) == 1, m
    k, w, h, b = m[0]
    return dict(arm=k, width=int(w), height=int(h), storage=int(b))


def summary(payload, baseline):
    data = list(csv.DictReader(io.StringIO(payload.decode())))
    reference = list(csv.DictReader(io.StringIO(baseline.decode())))
    assert len(data) == len(reference) == NU
    whole = frac = 0
    err = 0.0
    changed = extra = stopped = backwards = 0
    previous = None
    for i, (a, b) in enumerate(zip(data, reference)):
        q = int(a["q16"])
        assert q == int(b["q16"]) and i == int(a["i"]) == int(b["i"])
        assert len(bytes.fromhex(a["sha256"])) == 32
        f = q & 65535
        assert 0 <= q < 3072 * 65536 and int(a["denominator"]) > 0
        value = int(a["max_error"])
        assert 0 <= value <= 255 and bool(value) == bool(int(a["different"]))
        if f:
            frac = max(frac, value)
        else:
            whole = max(whole, value)
        pos = (q >> 16) + int(a["numerator"]) / int(a["denominator"])
        err = max(err, abs(pos - q / 65536.0))
        changed += a["sha256"] != b["sha256"]
        if previous:
            old, prev, prior, nominal = previous
            moved = a["sha256"] != prior
            if q != old:
                stopped += int(not moved and b["sha256"] != nominal)
                dx = (pos - prev + 1536) % 3072 - 1536
                backwards += int(
                    abs(dx) > 0.004 and dx * ((q / 65536 - old / 65536 + 1536) % 3072 - 1536) < 0
                )
            else:
                extra += int(moved and b["sha256"] == nominal)
        previous = q, pos, a["sha256"], b["sha256"]
    valid = whole == 0 and frac <= 1 and err <= 0.004 and stopped == backwards == 0
    return dict(
        whole=whole,
        fractional=frac,
        error_px=err,
        changed=changed,
        stopped=stopped,
        reverse=backwards,
        extra=extra,
        passed=valid,
        last=data[-1]["sha256"],
    )


def run(folder, mode):
    if not __debug__ or os.getenv("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable assertions, disable inherited GPU validation.")
    folder.mkdir(parents=True, exist_ok=False)
    files = [
        "KIT.sha256",
        *(
            str(OUT / s)
            for s in (
                "test",
                "run",
                "energy",
                "scroll.metallib",
                "direct.metallib",
                "client.m",
                "bench.m",
                "Arrival.h",
                "Events.h",
                "Layer.h",
                "Glide.h",
                "Relay.h",
            )
        ),
    ]
    meta = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        mode=mode,
        inputs={s: sha(Path(s)) for s in files},
        checks={},
        logs={},
    )
    tapes = {name: Path(name + ".tape").read_bytes() for name in ("normal", "stress")}

    def save():
        (folder / "environment.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")

    for arm in ARMS:
        result = call(arm, "audit", tapes["normal"])
        if arm == "N":
            reference = result.stdout
        p = folder / (arm + ".csv")
        p.write_bytes(result.stdout)
        info = meta["checks"][arm] = dict(
            **geometry(result.stderr), **summary(result.stdout, reference), sha256=sha(p)
        )
        print(
            arm,
            info["storage"],
            info["width"],
            info["height"],
            {
                k: info[k]
                for k in ("whole", "fractional", "error_px", "stopped", "reverse", "extra", "passed")
            },
            flush=True,
        )
        if arm != "N" and info["passed"]:
            output = call(arm, "sweep", tapes["normal"])
            assert geometry(output.stderr) == geometry(result.stderr)
            assert output.stdout == b"all 3072 integer origins matched\n"
            info["origins"] = 3072
        save()
    if mode == "audit":
        return
    checks = meta["checks"]
    assert all(r["passed"] and r["last"] == checks["N"]["last"] for r in checks.values()), (
        "Image check failed"
    )
    plan = list(ordering())
    if mode == "probe":
        plan = [r for r in plan if r[0] == "stress" and r[1] == 1]
    meta["schedule"] = plan
    power = folder / "energy.csv"
    with power.open("xb") as f:
        meter = subprocess.Popen([OUT / "energy", "--residency"], stdout=f)
        try:
            for i, (name, block, phase, arm) in enumerate(plan, 1):
                assert meter.poll() is None
                log = call(arm, "run", tapes[name], phase).stdout
                key = f"{name}-{block}-{arm}"
                report = json.loads(log.split(b"\n", 1)[0])
                assert (
                    report["arm"] == arm
                    and report["phase"] == phase
                    and report["final"] == checks[arm]["last"]
                )
                path = folder / (key + ".log.gz")
                path.write_bytes(gzip.compress(log, mtime=0))
                meta["logs"][key] = sha(path)
                print(i, key, report["attempts"], report["thermal"], report["incomplete"], flush=True)
                save()
        finally:
            meter.terminate()
            meta["status"] = meter.wait(timeout=10)
    assert meta["status"] == 0
    meta["meter"] = sha(power)
    save()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("mode", nargs="?", choices=("audit", "probe", "time"), default="audit")
    a = p.parse_args()
    try:
        run(a.folder, a.mode)
    except subprocess.CalledProcessError as e:
        if e.stderr:
            print(e.stderr.decode()[-2200:])
        raise
