"""Run in a verified guarded kit after its short-interval measurement."""

from pathlib import Path
import argparse, csv, io, gzip, hashlib, json, os, platform, subprocess as sp, time
from random import Random

SEED = 25817492
BIN = Path("build/paired")


def schedule():
    random = Random(SEED)
    orders = ["SR", "RS"] * 4
    random.shuffle(orders)
    for half in (0, 1):
        phases = list(range(8))
        random.shuffle(phases)
        for j, phase in enumerate(phases):
            group = orders[phase]
            for arm in group[::-1] if half else group:
                yield 1 + 8 * half + j, arm, phase


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(p, d):
    p.write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")


def collect(folder, reference, probe):
    if not __debug__ or os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Enable assertions and disable validation for timing.")
    sp.run(["shasum", "-a", "256", "-c", "--quiet", "KIT.sha256"], check=True)
    audit = json.loads((reference / "environment.json").read_text())
    assert not audit["probe"] and not folder.exists()
    assert all(sha(Path(k)) == v for k, v in audit["source"].items())
    assert platform.mac_ver()[0] == audit["os"]
    assert (
        sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        == audit["machine"]
    )
    meter = BIN / "continuous-energy"
    sp.run(
        [
            "xcrun",
            "clang",
            "-O2",
            "-std=gnu11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fobjc-arc",
            "lab/energy.m",
            "-framework",
            "Foundation",
            "-framework",
            "QuartzCore",
            "-o",
            meter,
        ],
        check=True,
    )
    folder.mkdir(parents=True)
    tapes = {arm: Path(f"input-{arm}.txt").read_bytes() for arm in "SR"}
    order = list(schedule())[: 2 if probe else 32]
    config = {
        "source": audit["source"],
        "device": audit["machine"],
        "os": audit["os"],
        "seed": SEED,
        "probe": probe,
        "order": order,
        "reference": sha(reference / "environment.json"),
        "runner": sha(Path(__file__)),
        "meter": sha(meter),
        "images": {},
    }
    for arm, tape in tapes.items():
        assert tape == (reference / f"input-{arm}.txt").read_bytes()
        check = sp.check_output(
            [BIN / "test", arm, "audit"],
            input=tape,
            timeout=180,
            env={**os.environ, "MTL_DEBUG_LAYER": "1"},
        )
        rows = list(csv.DictReader(io.StringIO(check.decode())))
        assert len(rows) == 1215 and all(
            int(r["max_error"]) <= int(bool(int(r["q16"]) % 65536)) for r in rows
        )
        expected = "".join(f"{r['i']},{r['q16']},{r['sha256']}\n" for r in rows).encode() * 2
        assert expected == gzip.decompress((reference / f"audit-{arm}.csv.gz").read_bytes())
        config["images"][arm] = rows[-1]["sha256"]
        print(arm, "confirmed all images", flush=True)
    write(folder / "environment.json", config)

    with (folder / "energy.csv").open("wb") as f:
        proc = sp.Popen([meter, "--residency"], stdout=f)
        try:
            until = time.monotonic() + 30
            while proc.poll() is None and f.tell() < 250 and time.monotonic() < until:
                time.sleep(0.1)
            if proc.poll() is not None or f.tell() < 250:
                raise RuntimeError("No GPU energy channel. No timed run started.")
            for i, (block, arm, phase) in enumerate(order, 1):
                out = sp.check_output([BIN / "test", arm, str(phase)], input=tapes[arm], timeout=90)
                head, raw = out.split(b"\n", 1)
                frames, events = raw.split(b"EVENTS\n", 1)
                name = f"{arm}-{block}"
                row = json.loads(head)
                for key, filename, data in (
                    ("sha256", name, frames),
                    ("event_sha256", "events-" + name, events),
                ):
                    path = folder / (filename + ".csv.gz")
                    path.write_bytes(gzip.compress(data, mtime=0))
                    row[key] = sha(path)
                row.update(trial=name, index=i, block=block, status=0)
                write(folder / (name + ".json"), row)
                assert row["arm"] == arm and row["phase"] == phase and row["count"] == 1215
                assert row["last"] == config["images"][arm] and proc.poll() is None
                print(i, name, "thermal", row["thermal"], flush=True)
            time.sleep(0.4)
        finally:
            proc.terminate()
            config["status"] = proc.wait(timeout=10)
    assert not config["status"]
    config["energy"] = sha(folder / "energy.csv")
    write(folder / "environment.json", config)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--reference", type=Path, default=Path("measure"))
    p.add_argument("--probe", action="store_true")
    opt = p.parse_args()
    collect(opt.folder, opt.reference, opt.probe)
