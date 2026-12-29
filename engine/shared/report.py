"""Compare early paint and first GPU read in 32 new processes. Verify saved measurements without a GPU."""

import argparse, csv, hashlib, io, json, os, platform, subprocess
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
SOURCES = (
    "PLAN.md",
    "DMDictionary.h",
    "Worker.h",
    "build.sh",
    "prepare.py",
    "report.py",
    "../peak/DMOnePaint.h",
    "../peak/UsageTrace.h",
    "../peak/prepare.py",
)
ORDER = ("DLTS", "LSDT", "STLD", "TDSL") * 2
STAGES = "start library renderer pipeline encoded painted mapped ready first done reader consumed released".split()
FIELDS = "footprint peak graphics metal resident anon".split()
TIMES = "cpu_ms wall_ms gpu_ms".split()
BUILDS = (
    "Worker.m",
    "client.m",
    "Adapter.h",
    "Viewport.h",
    "direct.metallib",
    "scroll.metallib",
    "run",
    "UsageTrace.h",
    "DMRingPage.m",
    "DMRingPage.h",
    "DMRows.h",
    "DMRing.h",
)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def serialize(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def collect(kit, output, reference):
    kit = kit.resolve()
    subprocess.run([HERE / "build.sh", kit], check=True)
    assert all(sha(kit / t) == sha(reference / t) for t in ("KIT.sha256", "RING.sha256"))
    output.mkdir(parents=True)
    built = kit / "build/shared"
    manifest = dict(
        machine=subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip(),
        os=platform.mac_ver()[0],
        sources={t: sha(HERE / t) for t in SOURCES},
        generated={f: sha(built / f) for f in BUILDS},
        images={},
        origins={},
        inputs={n: sha(kit / n) for n in ("KIT.sha256", "RING.sha256", "ring/normal.tape")},
    )
    assert manifest["machine"] == json.loads((reference / "environment.json").read_text())["machine"]

    def call(k, mode):
        return subprocess.check_output(
            [built / "run", "R", "0", mode],
            cwd=kit,
            input=(kit / "ring/normal.tape").read_bytes(),
            env={**os.environ, "MTL_DEBUG_LAYER": "1" if mode != "run" else "0", "WORKER": k},
            timeout=180,
        )

    for k in "DLST":
        sweep = call(k, "sweep")
        assert sweep == b"all 3072 integer origins matched\n"
        manifest["origins"][k] = 3072
        data = call(k, "audit")
        assert data == (reference / "R.csv").read_bytes(), k
        manifest["images"][k] = hashlib.sha256(data).hexdigest()
        print(k, "all 1215 requested images matched", flush=True)
    rows = []
    for block, order in enumerate(ORDER, 1):
        for i, k in enumerate(order):
            vals = list(csv.DictReader(io.StringIO(call(k, "run").decode())))
            assert [r["stage"] for r in vals] == STAGES and all(r["method"] == k for r in vals)
            rows.extend(dict(block=block, position=i + 1, **r) for r in vals)
    (output / "observations.csv").write_bytes(serialize(rows))
    manifest["raw"] = sha(output / "observations.csv")
    (output / "environment.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def check(output, reference, write):
    m = json.loads((output / "environment.json").read_text())
    assert m["machine"] == json.loads((reference / "environment.json").read_text())["machine"]
    assert m["sources"] == {n: sha(HERE / n) for n in SOURCES}
    assert set(m["generated"]) == set(BUILDS) and all(
        len(bytes.fromhex(s)) == 32 for s in m["generated"].values()
    )
    assert m["origins"] == {k: 3072 for k in "DLST"}
    assert m["images"] == {k: sha(reference / "R.csv") for k in "DLST"}
    assert m["raw"] == sha(output / "observations.csv")
    for n in ("KIT.sha256", "RING.sha256"):
        assert m["inputs"][n] == sha(reference / n)
    digest = next(
        x.split()[0]
        for x in (reference / "RING.sha256").read_text().splitlines()
        if x.endswith("  ring/normal.tape")
    )
    assert m["inputs"]["ring/normal.tape"] == digest
    rows = list(csv.DictReader((output / "observations.csv").open()))
    assert len(rows) == len(STAGES) * 4 * len(ORDER)
    index = {}
    for i, r in enumerate(rows):
        n, stage = divmod(i, len(STAGES))
        b, j = divmod(n, 4)
        k = ORDER[b][j]
        assert (int(r["block"]), int(r["position"]), r["method"], r["stage"]) == (
            b + 1,
            j + 1,
            k,
            STAGES[stage],
        )
        cur = {h: float(r[h]) for h in (*TIMES, *FIELDS)}
        assert cur["peak"] >= cur["footprint"] > 0 and cur["gpu_ms"] >= 0
        assert bool(cur["gpu_ms"]) == (
            STAGES[stage] in ("consumed", "released") or (stage >= 5 and k == "D")
        )
        if stage:
            assert all(cur[h] >= last[h] for h in ("cpu_ms", "wall_ms", "gpu_ms", "peak"))
        if STAGES[stage] == "consumed":
            assert cur["gpu_ms"] > last["gpu_ms"]
        elif stage and not (k == "D" and STAGES[stage] == "painted"):
            assert cur["gpu_ms"] == last["gpu_ms"]
        last = cur
        index[k, b, STAGES[stage]] = cur
    summary = []
    pairs = []
    for k in "DLST":
        for stage in STAGES:
            group = [index[k, b, stage] for b in range(8)]
            s = dict(method=k, stage=stage)
            for h in (*TIMES, *FIELDS):
                if h == "gpu_ms" and stage in STAGES[:5]:
                    s[h] = ""
                else:
                    s[h if h in TIMES else h + "_mib"] = round(
                        median(r[h] for r in group) / (1 if h in TIMES else 2**20), 6
                    )
            summary.append(s)
            if stage in ("ready", "done", "consumed"):
                print(
                    k,
                    stage,
                    *(
                        round(s[h], 3)
                        for h in (
                            "cpu_ms",
                            "wall_ms",
                            "gpu_ms",
                            "footprint_mib",
                            "peak_mib",
                            "metal_mib",
                        )
                    ),
                )
    for stage in ("ready", "done", "consumed"):
        for a, k in ("DL", "DS", "DT", "LS", "ST"):
            for key in (*TIMES, "footprint", "peak"):
                x = [index[a, b, stage][key] for b in range(8)]
                y = [index[k, b, stage][key] for b in range(8)]
                pairs.append(
                    dict(
                        control=a,
                        stage=stage,
                        test=k,
                        metric=key,
                        lower=sum(j < i for i, j in zip(x, y)),
                        delta=round(median(j - i for i, j in zip(x, y)), 6),
                        percent=round(median(100 * (j / i - 1) for i, j in zip(x, y)), 6)
                        if min(x) > 0
                        else "",
                    )
                )
    for f, items in (("summary", summary), ("paired", pairs)):
        dest = output / (f + ".csv")
        if write:
            dest.write_bytes(serialize(items))
        assert dest.read_bytes() == serialize(items)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collect", type=Path, help="Kit after its ring validation")
    cli.add_argument("--reference", type=Path, default=HERE.parent / "ring" / "m5")
    cli.add_argument("output", type=Path, nargs="?", default=HERE / "m5")
    a = cli.parse_args()
    if a.collect:
        collect(a.collect, a.output, a.reference)
    check(a.output, a.reference, bool(a.collect))
