"""Run the retained page idle test inside a built component kit or check saved rows."""

import argparse, csv, json, os, platform, math, statistics as st, hashlib, subprocess as sp
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYS = ("AH", "PH", "AE", "PE", "AC", "PC")
LABELS = "arm,warm,changed,idle,end,warm_graphics,idle_graphics,change,change_cpu,quiet"
for phase in ("first", "next"):
    LABELS += "," + ",".join(
        phase + "_" + k for k in ("entry", "submit", "return", "start", "finish", "cpu")
    )
LABELS += ",sha256"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def plan():
    for n in range(6):
        for delta in (0, 1, 5, 2, 4, 3):
            yield n + 1, KEYS[(n + delta) % 6]


def build():
    out = Path("build/component")
    sp.run(["shasum", "-a", "256", "-c", "--quiet", "KIT.sha256"], check=True)
    sp.run(
        [
            "xcrun",
            "clang",
            "-std=gnu11",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Wno-unused-function",
            "-mmacosx-version-min=26.0",
            "-fobjc-arc",
            "-Ibuild/component",
            "-Iengine",
            "-Isurface/arrival/direct",
            "-Isurface/arrival/admission",
            "-Isurface/relay",
            "-Ibuild/tile",
            "-Isrc",
            "-Isurface/tile",
            "-Isurface/composition",
            "-Isurface/bands",
            "-Isurface/center",
            "-framework",
            "CoreText",
            "-framework",
            "AppKit",
            "-framework",
            "Metal",
            "-framework",
            "QuartzCore",
            "-framework",
            "IOSurface",
            HERE / "wake.m",
            "engine/DMScroll.m",
            "build/tile/Renderer.m",
            "src/Pack.c",
            "build/tile/Metal4.m",
            "build/tile/libscroll.a",
            "-o",
            out / "wake",
        ],
        check=True,
    )
    return out / "wake"


def run(folder):
    if os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Turn off inherited validation for timing.")
    exe = build()
    folder.mkdir(parents=True, exist_ok=False)
    meta = dict(
        machine=sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
        os=platform.mac_ver()[0],
        kit=digest(Path("KIT.sha256")),
        host=digest(HERE / "wake.m"),
        runner=digest(Path(__file__)),
        binary=digest(exe),
        headers={
            k: digest(exe.parent / k)
            for k in ("Direct.h", "bench.m", "Arrival.h", "Relay.h", "Glide.h", "direct.metallib")
        },
    )
    with (folder / "raw.csv").open("x") as f:
        f.write("block," + LABELS + "\n")
        for n, key in plan():
            line = sp.check_output(
                [exe, key], env={**os.environ, "MTL_DEBUG_LAYER": "0"}, timeout=15, text=True
            )
            assert line.startswith(key + ",") and line.count("\n") == 1
            f.write(f"{n}," + line)
            f.flush()
            print(n, key, flush=True)
    meta["data"] = digest(folder / "raw.csv")
    (folder / "environment.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")


def records(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def prices(folder, ref):
    m = json.loads((folder / "environment.json").read_text())
    raw = folder / "raw.csv"
    assert (
        m["data"] == digest(raw)
        and m["runner"] == digest(Path(__file__))
        and m["host"] == digest(HERE / "wake.m")
    )
    baseline = json.loads((ref / "environment.json").read_text())
    assert (
        m["kit"] == baseline["inputs"]["KIT.sha256"]
        and m["os"] == baseline["os"]
        and m["machine"] == baseline["machine"]
    )
    for k, sha in m["headers"].items():
        assert sha == baseline["inputs"]["build/component/" + k]
    wanted = {}
    for name in "AP":
        path = ref / (name + ".csv")
        assert digest(path) == baseline["checks"][name]["sha256"]
        check = records(path)[34]
        assert int(check["q16"]) == 13238272
        wanted[name] = check["sha256"]
    rows = records(raw)
    assert [(int(r["block"]), r["arm"]) for r in rows] == list(plan())
    for r in rows:
        key = r["arm"]
        assert r["sha256"] == wanted[key[0]]
        d = {k: float(v) for k, v in r.items() if k not in ("arm", "sha256")}
        assert all(math.isfinite(v) and v >= 0.0 for v in d.values())
        assert d["quiet"] >= 0.999 and d["first_finish"] <= d["next_entry"]
        assert d["next_entry"] >= d["first_entry"] + 1 / 120 - 0.0001
        v = dict(
            key=key,
            block=int(d["block"]),
            change_ms=d["change"] * 1000,
            change_cpu_ms=d["change_cpu"] * 1000,
        )
        for k in ("warm", "changed", "idle", "end", "warm_graphics", "idle_graphics"):
            v[k + "_mib"] = d[k] / 2**20
        for idx, prefix in enumerate(("first_", "next_")):
            entry, submit, returned, start, finish = (
                d[prefix + y] for y in ("entry", "submit", "return", "start", "finish")
            )
            assert entry <= submit <= returned and submit <= start < finish
            v[prefix + "setup_ms"] = (submit - entry) * 1000
            v[prefix + "gpu_ms"] = (finish - start) * 1000
            v[prefix + "cpu_ms"] = d[prefix + "cpu"] * 1000
            v[prefix + "ms"] = (finish - d["first_entry"] - idx / 120) * 1000
        yield v


def verify(folder, ref):
    names = ["warm_mib", "idle_mib", "end_mib", "change_ms", "first_setup_ms", "first_ms", "next_ms"]
    records = list(prices(folder, ref))
    print("mode", *names, "max_first_ms max_next_ms misses")
    for key in KEYS:
        v = [x for x in records if x["key"] == key]
        assert len(v) == 6
        print(
            key,
            *[round(st.median(r[k] for r in v), 3) for k in names],
            *[round(max(r[k] for r in v), 3) for k in ("first_ms", "next_ms")],
            sum(r[k] > 1000 / 120 for r in v for k in ("first_ms", "next_ms")),
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?")
    cli.add_argument("--reference", type=Path)
    cli.add_argument("--collect", action="store_true")
    opt = cli.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    if opt.folder:
        if opt.collect:
            run(opt.folder)
        verify(opt.folder, opt.reference or Path("measure"))
    else:
        assert not opt.collect and not opt.reference
        for chip in ("m4", "m5"):
            print(chip)
            verify(HERE / chip, HERE.parent / chip)
