#!/usr/bin/env python3
"""Verify hashes and reconstruct every table without writing to the measurements."""

from pathlib import Path
import argparse, csv, gzip, hashlib, json, shlex, tarfile
from tempfile import TemporaryDirectory
from score import ROOT, score, sha
from analyze import process, write_table
import diagnose, motion, pair, throughput, coast, mixed, wake, continuous, finish, heap

DATA = ROOT / "lab/data"
MATRICES = json.loads((ROOT / "lab/matrix.json").read_text())
SOURCES = {
    "scheduling": "scheduling/observed-files.tar.gz",
    "counters": "sources/aff01d2.tar.gz",
    "render": "sources/aff01d2.tar.gz",
    "sampling": "sources/5a77588.tar.gz",
}
SOURCES.update(
    {name: "sources/c222ff8.tar.gz" for name in ["validation", "second", "long", "pair", "mirror"]}
)
SOURCES["wake"] = SOURCES["touch"] = "sources/99582dd.tar.gz"
SOURCES["sustained"] = "sources/c4e2b25.tar.gz"
SOURCES["source"] = "sources/41441d9.tar.gz"
SOURCES["mixed"] = "sources/88e74bc.tar.gz"
SOURCES["gap"] = "sources/cb3452d.tar.gz"
SOURCES["flick"] = "sources/9f69925.tar.gz"
SOURCES["tail"] = "sources/1b3e4ac.tar.gz"
SOURCES["coast"] = "sources/5f7405d.tar.gz"
EXTRA = {"unsupported": "unsupported/sources.tar.gz", "rejected-pair": "rejected-pair/observed.tar.gz"}


def compare(path, rows):
    with TemporaryDirectory() as tmp:
        replay = Path(tmp) / "table.csv"
        write_table(replay, rows)
        if replay.read_bytes() != path.read_bytes():
            raise ValueError("Table mismatch in " + str(path))


def check_sources(hashes, tar=None):
    if tar:
        with tarfile.open(DATA / tar, "r:gz") as f:
            for path, h in hashes.items():
                assert hashlib.sha256(f.extractfile(path).read()).hexdigest() == h, (tar, path)
    else:
        for path, h in hashes.items():
            assert sha(ROOT / path) == h, path


def verify_matrix(name):
    d = DATA / name
    env = json.loads((d / "environment.json").read_text())
    check_sources(env["source_sha256"], SOURCES.get(name))
    if name == "scheduling":
        # The timing host was compiled from an isolated tree while Pack.c was being authored.
        with tarfile.open(d / "build-inputs.tar.gz") as archive:
            assert "src/Pack.c" not in archive.getnames()
            for file in archive.getnames():
                if file.startswith("src/") and file not in ["src/", "src/scroll.metal"]:
                    assert (
                        hashlib.sha256(archive.extractfile(file).read()).hexdigest()
                        == env["source_sha256"][file]
                    )
        orig = json.loads((ROOT / "results/stream/environment.json").read_text())
        assert orig["shaders"] == env["shaders"]
    plan = MATRICES[name]
    assert env["plan"] == plan and env["suite"] == name
    assert len(env["schedule"]) == plan["rounds"]
    expected = set()
    for i, row in enumerate(env["schedule"], 1):
        assert len(row) == len(set(row)) and set(row) == set(plan["paths"])
        if i % 2 == 0:
            assert row == env["schedule"][i - 2][::-1]
        for label in row:
            trial = f"{label}-{i:02}"
            expected.add(trial)
            record = json.loads((d / (trial + ".json")).read_text())
            args = [
                "--seconds",
                str(float(plan["seconds"])),
                "--warmup",
                str(float(plan.get("warmup", 1))),
            ]
            assert record["args"] == args + shlex.split(plan["paths"][label]), trial
            assert not record["exit_status"] and not record["errors"] and not record["overflow"]
    assert {p.stem for p in d.glob("*-*.json")} == expected
    assert {p.name[:-7] for p in d.glob("*-*.csv.gz")} == expected
    trials = []
    summary = process(d, write=False, run_sink=trials)
    compare(d / "summary.csv", summary)
    compare(d / "runs.csv", trials)
    runs, table = score(d, write=False)
    compare(d / "trials.csv", runs)
    compare(d / "score.csv", table)
    if plan.get("energy"):
        bins, diagnosis = diagnose.inspect(d, write=False)
        compare(d / "bins.csv", bins)
        compare(d / "diagnosis.csv", diagnosis)
    if name in ("mixed", "wake", "touch", "source", "sustained"):
        paths = {
            shlex.split(cmd)[shlex.split(cmd).index("--replay-motion") + 1]
            for cmd in plan["paths"].values()
        }
        check_sources({path: sha(ROOT / path) for path in paths}, SOURCES[name])
        for file, rows in wake.analyze(d, write=False).items():
            compare(d / file, rows)
    if name == "sustained":
        for file, rows in continuous.analyze(d, write=False).items():
            compare(d / file, rows)
    if name in ("mixed", "source", "sustained"):
        for file, rows in finish.analyze(d, write=False).items():
            compare(d / file, rows)
        for file, rows in mixed.evaluate(d, write=False).items():
            compare(d / file, rows)
    if name in ("coast", "tail", "flick", "gap"):
        compare(d / "coast.csv", coast.evaluate(d, write=False))
    if (d / "motion.csv").exists():
        compare(d / "motion.csv", motion.decompose(d, write=False))
    print(name, len(runs), "processes", sum(t["submitted"] for t in runs), "submissions")
    return runs


def confirm_negative():
    for name in EXTRA:
        d = DATA / name
        env = json.loads(
            (d / ("environment.json" if name == "unsupported" else "plan.json")).read_text()
        )
        check_sources(env.get("sources") or env["source_sha256"], EXTRA[name])
        records = []
        for p in d.glob("*-*.json"):
            meta = json.loads(p.read_text())
            trace = p.with_suffix(".csv.gz")
            assert sha(trace) == meta["trace_sha256"]
            with gzip.open(trace, "rt") as f:
                assert sum(1 for r in csv.DictReader(f)) == meta["callbacks_total"]
            records.append(meta)
        if name == "rejected-pair":
            assert any(m["exit_status"] != 0 and not m["visible_start"] for m in records)
        else:
            assert "CAMetalDrawableInvalidOperation" in (d / "reason.txt").read_text()
        print("Excluded", name, len(records), "complete logs")


def verify_extra(name):
    d = DATA / name
    if name in ["throughput", "trim", "fractional"]:
        meta = json.loads((d / "manifest.json").read_text())
        check_sources(meta["sources"], name + "/build-inputs.tar.gz")
        rows = throughput.process(d, write=False)
        compare(d / "per_draw.csv", rows)
        print(
            name,
            len(rows),
            "blocks",
            sum(int(r["batches"]) * int(r["passes"]) for r in rows),
            "offscreen passes",
        )
    elif name == "heap":
        manifest = json.loads((d / "manifest.json").read_text())
        check_sources(manifest["files"], "sources/99d1ebd.tar.gz")
        rows = heap.analyze(d)
        compare(d / "summary.csv", rows)
        print(
            name,
            len(rows),
            "diagnostic launches",
            sum(r["submissions"] for r in rows),
            "profiled submissions",
        )
    elif name in ["pair", "mirror"]:
        plan = json.loads((d / "plan.json").read_text())
        check_sources(plan["sources"], SOURCES.get(name))
        assert plan["order"] == [i ^ plan.get("subject", 0) for i in pair.ORDER]
        records = pair.analyze(d, write=False)
        compare(d / "pairs.csv", records)
        print(
            name, len(records), "paired launches", sum(r["pairs"] for r in records), "matched targets"
        )
    else:
        raise ValueError(name)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Python assertions must be enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suites", nargs="*")
    args = parser.parse_args()
    confirm_negative()
    for name in args.suites or [
        *MATRICES,
        "pair",
        "mirror",
        "throughput",
        "trim",
        "fractional",
        "heap",
    ]:
        if name in MATRICES:
            verify_matrix(name)
        else:
            verify_extra(name)
