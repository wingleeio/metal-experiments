"""Separate queue age from queue type. Run from the built slots kit or audit saved traces."""

from pathlib import Path
import argparse, csv, hashlib, json, os, platform, statistics as st, subprocess as sp, sys

HERE = Path(__file__).resolve().parent
CASES = ("same", "draw", "draw_keep", "reuse", "reuse_keep")
MIB = 1048576


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def order():
    for i in range(len(CASES)):
        for case in CASES[i:] + CASES[:i]:
            yield i + 1, case


def build():
    # Keep the measured slots sources and all original binaries unmodified.
    folder = Path("build/lifetime")
    folder.mkdir(exist_ok=True, parents=True)
    base = Path("build/slots")
    src = Path("surface/arrival/slots")
    for name in ("scroll.metallib", "direct.metallib"):
        (folder / name).write_bytes((base / name).read_bytes())

    def change(s, a, b):
        assert s.count(a) == 1
        return s.replace(a, b)

    h = change(
        (base / "Direct.h").read_text(),
        "static void configure(char client) {",
        """
static id<MTLCommandQueue> preparation;
static void configure(char client) {""",
    )
    h = change(
        h,
        "    if (reuse) {\n        caQueue = nil;",
        """    const char *s = getenv("QUEUE_TEST");
    assert(s && (client == 'X' || client == 'Z'));
    if (strstr(s, "_keep")) preparation = caQueue;
    if (!reuse && strcmp(s, "same")) {
        caQueue = [device newCommandQueueWithMaxCommandBufferCount:8];
        assert(caQueue && caQueue != preparation);
    }
    if (reuse) {
        caQueue = nil;""",
    )
    (folder / "Direct.h").write_text(h)
    m = change(
        (src / "ledger.m").read_text(),
        "    dropSlots();",
        """    dropSlots();
    preparation = nil;""",
    )
    m = change(
        m,
        '        record("quiet");',
        """        record("quiet");
        // All work has drained. Check a single row without creating a
        // new destination or reading an image during the measured loop.
        unsigned char row[4 * 1531], hash[CC_SHA256_DIGEST_LENGTH];
        assert(W == 1531);
        [target getBytes:row bytesPerRow:4 * W fromRegion:MTLRegionMake2D(0, H / 2, W, 1) mipmapLevel:0];
        CC_SHA256(row, sizeof row, hash);
        fprintf(stderr,"row ");
        for (unsigned j = 0; j < sizeof hash; ++j) fprintf(stderr,"%02x",hash[j]);
        fprintf(stderr,"\\n");""",
    )
    (folder / "ledger.m").write_text(m)
    sp.run(
        [
            "xcrun",
            "clang",
            "-std=gnu11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            "-mmacosx-version-min=26.0",
            "-fobjc-arc",
            "-Ibuild/lifetime",
            "-Ibuild/slots",
            "-Isurface/arrival/slots",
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
            "QuartzCore",
            "-framework",
            "IOSurface",
            "-framework",
            "Metal",
            folder / "ledger.m",
            "build/tile/Renderer.m",
            "src/Pack.c",
            "build/tile/Metal4.m",
            base / "libscroll.a",
            "-o",
            folder / "test",
        ],
        check=True,
    )
    return folder


def collect(dest):
    if os.environ.get("MTL_DEBUG_LAYER") not in (None, "0"):
        raise RuntimeError("Disable inherited Metal validation")
    sp.run(["shasum", "-a", "256", "-c", "--quiet", "KIT.sha256"], check=True)
    folder = build()
    dest.mkdir(exist_ok=False)
    meta = dict(
        kit=sha(Path("KIT.sha256")),
        runner=sha(Path(__file__)),
        host=sha(folder / "ledger.m"),
        header=sha(folder / "Direct.h"),
        binary=sha(folder / "test"),
        machine=sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
        os=platform.mac_ver()[0],
        data={},
    )
    for i, case in order():
        arm = "Z" if case.startswith("reuse") else "X"
        obs = sp.run(
            [folder / "test", arm, "first"],
            env={**os.environ, "QUEUE_TEST": case, "MTL_DEBUG_LAYER": "0"},
            capture_output=True,
            check=True,
            timeout=30,
        )
        code, tag = obs.stderr.decode().strip().splitlines()[-1].split()
        assert code == "row" and len(bytes.fromhex(tag)) == 32
        key = case.replace("_", "-") + "-" + str(i)
        p = dest / (key + ".csv")
        p.write_bytes(obs.stdout)
        meta["data"][key] = {"row": tag, "sha": sha(p)}
        (dest / "environment.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(key, tag[:8], flush=True)


def verify(dest, source=None):
    meta = json.loads((dest / "environment.json").read_text())
    assert meta["runner"] == sha(Path(__file__)) and len(meta["data"]) == 25
    if source:
        assert meta["kit"] == sha(source / "KIT.sha256")
        control = json.loads((source / "environment.json").read_text())
        assert (meta["machine"], meta["os"]) == (control["machine"], control["os"])
    assert len({r["row"] for r in meta["data"].values()}) == 1
    result = {case: [] for case in CASES}
    stages = (
        ["start", "prepared", "before"] + ["warm"] * 5 + ["batch"] * 7 + ["quiet", "released", "idle"]
    )
    for i, case in order():
        key = case.replace("_", "-") + "-" + str(i)
        p = dest / (key + ".csv")
        assert sha(p) == meta["data"][key]["sha"]
        with p.open() as f:
            rows = list(csv.DictReader(f))
        assert [r["stage"] for r in rows] == stages
        assert [int(r["frames"]) for r in rows] == [0] * 3 + [2**j for j in range(12)] + [2048] * 3
        for r in rows:
            assert r["arm"] == ("Z" if case.startswith("reuse") else "X")
        assert float(rows[-1]["seconds"]) >= 1.0
        result[case].append(
            [int(r["footprint"]) / MIB for r in (rows[1], rows[3], rows[-4], rows[-1])]
            + [int(rows[-3]["peak"]) / MIB]
        )
    print(meta["machine"], "ready / first / 2048 / idle / peak through quiet in MiB")
    for k, data in result.items():
        print(k, *(round(st.median(g), 2) for g in zip(*data)))
    for k in ("draw", "reuse"):
        print(
            k,
            "peak cost of retaining preparation queue in each block",
            *[round(y[-1] - x[-1], 2) for x, y in zip(result[k], result[k + "_keep"])],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--collect", action="store_true")
    a = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions.")
    if a.folder:
        if a.collect:
            collect(a.folder)
        verify(a.folder)
    else:
        assert not a.collect
        for chip in ("m4", "m5"):
            verify(HERE / ("queues-" + chip), HERE / chip)
