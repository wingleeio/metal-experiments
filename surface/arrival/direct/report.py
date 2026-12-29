"""Audit the four final passes. Treat any omitted or late request as a miss."""

from __future__ import annotations
import argparse, csv, io, json, statistics as st, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.admission import schedule, report as base
from surface.arrival.direct import host, package
from surface.arrival.direct.package import sha, digest, HERE, ROOT
from surface.arrival.phase import compare, cover
from surface.bands.run import quality
from surface.center.report import meter

PAIRS = ("NF", "NX", "ND", "FX", "FD", "XD")
EXTRA = (
    "storage_mib",
    "setup_cpu_ms",
    "setup_ms",
    "ready_mib",
    "receipt_p99_us",
    "due_p99_us",
    "gpu_mj",
)
MIB = 2**20


def readcsv(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def sources(meta, folder, build, tapes, kit=package, directory="direct", *, extension=None):
    inputs = meta["inputs"]
    assert inputs["KIT.sha256"] == sha(folder / "KIT.sha256")
    manifest = {}
    for row in (folder / "KIT.sha256").read_text().splitlines():
        hash, name = row.split("  ", 1)
        assert len(bytes.fromhex(hash)) == 32 and name not in manifest
        manifest[name] = hash
    files = kit.files(tapes, False)
    assert set(manifest) == set(files) | {k for k in kit.SOURCES if k.startswith("build/")}
    for k, raw in files.items():
        assert manifest[k] == digest(raw), k

    # An extension can replace the final program and the compiled library.
    # Reconstruct the exact underlying component client before patching it.
    target, shader, update, *headers = extension or (
        directory,
        manifest[f"build/{directory}/direct.metallib"],
        None,
    )
    prefix = f"build/{target}/"

    def match(name, value):
        assert inputs[prefix + name] == value, name

    for name in ("Arrival.h", "Events.h", "Relay.h", "Glide.h"):
        match(name, sha(build / name))
    match("Layer.h", sha(ROOT / "surface/relay/Layer.h"))
    match("scroll.metallib", manifest["build/tile/scroll.metallib"])
    match("direct.metallib", shader)
    layers = [
        ("base.m", "surface/center/bench.m", "surface/relay/bench.patch"),
        ("bench.m", build / "base.m", "surface/relay/paired/bench.patch"),
        ("standard.m", "surface/arrival/admission/test.m", "surface/arrival/direct/client.patch"),
    ]
    if directory in ("slots", "dispatch", "component"):
        srcdir = "engine" if directory == "component" else f"surface/arrival/{directory}"
        layers.extend(
            [
                ("client.m", build / "standard.m", f"{srcdir}/client.patch"),
                (
                    "Direct.h",
                    "surface/arrival/direct/Direct.h",
                    f"{srcdir}/header.patch",
                ),
            ]
        )
    if extension:
        assert directory == "component"
        layers.append(("extended.m", build / "client.m", update))
        if headers:
            assert len(headers) == 1
            layers.append(("extended.h", build / "Direct.h", headers[0]))
    for name, src, p in layers:
        with (ROOT / p).open("rb") as patch:
            subprocess.run(
                ["patch", "-s", "-o", build / name, ROOT / src], stdin=patch, check=True, cwd=ROOT
            )
        if name == "extended.m":
            match("client.m", sha(build / name))
        elif name == "extended.h":
            match("Direct.h", sha(build / name))
        elif name == "Direct.h" and headers:
            continue
        elif name not in ("base.m", "standard.m") and not (extension and name == "client.m"):
            match(name, sha(build / name))
    if directory == "direct":
        match("client.m", sha(build / "standard.m"))
    for name in ("energy", "ledger" if directory == "slots" else "test", "run"):
        assert len(bytes.fromhex(inputs[prefix + name])) == 32


def audit_images(folder, m, tapes, reference=None):
    checks = m["checks"]
    assert set(checks) == set(host.ARMS)
    data = (folder / "N.csv").read_bytes()
    if reference is not None:
        path = reference / "R.images.csv"
        assert (
            sha(path)
            == json.loads((reference / "environment.json").read_bytes())["images"]["R"]["sha256"]
        )
        assert path.read_bytes() == data
    ref = readcsv(folder / "N.csv")
    stream = [(r[1] / 120.0, r[4]) for r in tapes["normal"] if not r[0] and r[2]]
    assert len(stream) == 1215
    for arm in host.ARMS:
        path = folder / (arm + ".csv")
        info = checks[arm]
        assert info["arm"] == arm and sha(path) == info["sha256"]
        assert info["storage"] > 0 and info["passed"] and info["last"] == checks["N"]["last"]
        if arm != "N":
            assert info["origins"] == 3072
        if arm in "NF":
            assert (info["width"], info["height"]) == (1531, 3074)
            assert info["storage"] == checks["N"]["storage"] >= 1531 * 3074 * 4
        elif arm == "D":
            assert not info["width"] and not info["height"]
        else:
            assert (info["width"], info["height"]) == (462, 1729)
            assert info["storage"] >= 4 * 462 * 1729 + 2 * (1531 + 3072)
        s = host.summary(path.read_bytes(), data)
        assert all(info[k] == v for k, v in s.items())
        rows = readcsv(path)
        q = quality(rows, ref, stream, 1531, 961)
        assert q["max_error"] <= 1 and q["hash_differences"] == info["changed"]
        assert q["stuck"] == q["reverse"] == 0 and q["extra"] == info["extra"]
        assert all(a["denominator"] == b["denominator"] for a, b in zip(rows, ref))
        yield dict(
            arm=arm,
            width=info["width"],
            height=info["height"],
            bytes=info["storage"],
            mib=info["storage"] / MIB,
            whole=info["whole"],
            fractional=info["fractional"],
            **{
                k: q[k]
                for k in (
                    "count",
                    "integer",
                    "peak_px",
                    "max_pair_px",
                    "hash_differences",
                    "stuck",
                    "reverse",
                    "extra",
                )
            },
        )


def pairs(rows, comparisons=PAIRS):
    norms = [r for r in rows if r["scenario"] == "normal"]
    for a, b in comparisons:
        blocks = []
        for n in range(1, 9):
            group = [r for r in norms if r["block"] == n]
            assert len(group) == 4
            lhs, rhs = ([r for r in group if r["arm"] == k][0] for k in (a, b))
            blocks.append((lhs, rhs, group.index(lhs) < group.index(rhs)))
        saved = sum(y["gpu_mj"] < x["gpu_mj"] for x, y, _ in blocks)
        order = [
            st.median(y["gpu_mw"] - x["gpu_mw"] for x, y, f in blocks if f == prior)
            for prior in [True, False]
        ]

        def pooled(i):
            return sum(p[i]["gpu_mj"] for p in blocks) / sum(p[i]["seconds"] for p in blocks)

        delta = pooled(1) - pooled(0)
        costs = ["cpu_ms", "gpu_ms", "end_mib", "gpu_mw"]
        lower = lambda x, y: all(y[k] < x[k] for k in costs)
        yield dict(
            reference=a,
            arm=b,
            four=sum(lower(x, y) for x, y, _ in blocks),
            plus_misses=sum(lower(x, y) and y["missed"] <= x["missed"] for x, y, _ in blocks),
            energy_lower=saved,
            first_mw=order[0],
            second_mw=order[1],
            reference_mw=pooled(0),
            pooled_mw=pooled(1),
            delta_mw=delta,
            passed=int(saved >= 7 and max(order) < 0 and delta < 0),
        )


def trials(
    folder,
    m,
    points,
    tapes,
    order=host.ordering,
    unpainted="D",
    *,
    view_arm=None,
    precalculated="",
    patched="",
):
    assert m["mode"] in ("time", "probe")
    plan = list(order())
    if m["mode"] == "probe":
        plan = [v for v in plan if v[0] == "stress" and v[1] == 1]
    assert m["status"] == 0 and m["meter"] == sha(folder / "energy.csv")
    assert m["schedule"] == [list(v) for v in plan] and len(m["logs"]) == len(plan)
    energy = meter(folder)
    previous = 0.0
    for spec in plan:
        group, n, phase, k = spec
        info = m["checks"][k]
        row, previous = base.costs(
            folder,
            {"log": m["logs"], "last": info["last"]},
            spec,
            tapes[group],
            points,
            energy,
            previous,
            policy="N",
            require_return=view_arm is not None,
            readonly_rows=view_arm is not None and k in view_arm,
            previews=k in precalculated,
            cpu_patch=k in patched,
        )
        q, frames, events = base.read(folder / f"{group}-{n}-{k}.log.gz")
        assert (
            q["storage"] == info["storage"]
            and q["sheet_height"] == info["height"]
            and q["sheet_width"] == info["width"]
        )
        assert (
            q["setup_ms"] > 0 and q["setup_cpu_ms"] > 0 and q["ready"] > 0 and q["peak"] >= q["ready"]
        )
        assert (q["paint_ms"] > 0) == (k not in unpainted)
        assert all(not r["waited"] and r["inflight"] <= 2 for r in frames)
        assert row["skipped"] + row["late"] == row["missed"] and row["retries"] >= 0
        actual = [r for r in frames if not r["code"]]

        def ready(r):
            return max(r["returned"], r["end"]) if view_arm is not None else r["end"]

        # G retains all movement even if the destination has no free slot.
        # On direct arms the counters refer to the logical motion owner only.
        row.update(
            storage_mib=q["storage"] / MIB,
            ready_mib=q["ready"] / MIB,
            paint_ms=q["paint_ms"],
            setup_cpu_ms=q["setup_cpu_ms"],
            setup_ms=q["setup_ms"],
            due_p99_us=base.pct([1.0e6 * (ready(r) - r["due"]) for r in actual]),
        )
        yield row


def audit(folder, write=False, reference=None):
    m = json.loads((folder / "environment.json").read_bytes())
    if reference is None:
        model = {"Apple M5 Max": "m5", "Apple M4 Pro": "m4"}.get(m["machine"])
        if model and m["mode"] == "time" and folder.resolve() == (HERE / model).resolve():
            reference = HERE.parent / "cost" / model
    with TemporaryDirectory() as t:
        build = Path(t).resolve() / "candidate"
        points, tapes = schedule.tape(cover.compile_owner(build, "G"))
        sources(m, folder, build, tapes)
    checks = list(audit_images(folder, m, tapes, reference))
    tables = {"pixels": checks}
    if m["mode"] != "audit":
        rows = list(trials(folder, m, points, tapes))
        totals = list(base.totals(rows, host.ARMS))
        tables.update(
            trials=rows, summary=totals, differences=list(base.differences(rows, PAIRS, EXTRA))
        )
        if m["mode"] == "time":
            tables["paired"] = list(pairs(rows))
        for r in totals:
            print(
                m["machine"],
                r["scenario"],
                r["arm"],
                r["missed"],
                "/",
                r["requests"],
                "missed",
                *(f"{k} {r[k]:.2f}" for k in ("cpu_ms", "gpu_ms", "end_mib", "gpu_mw")),
            )
    for name, data in tables.items():
        compare.table(folder / (name + ".csv"), data, write)
    print("audited", m["machine"], m["mode"], "with", len(checks), "image comparisons")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?")
    p.add_argument("--write", action="store_true")
    p.add_argument("--reference", type=Path)
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if args.folder:
        audit(args.folder.resolve(), args.write, args.reference)
    else:
        assert not args.write and args.reference is None
        for label in ("m4", "m5"):
            audit(HERE / label)
