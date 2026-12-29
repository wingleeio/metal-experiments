"""Locate the first missed deadline for each local completion, retaining overlapping work."""

from __future__ import annotations
import argparse, csv, gzip, json, sys
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from surface.arrival.power import report
from surface.arrival.phase.compare import table
from surface.replica.diagnose import STAGES, crossing


def late(folder):
    meta = json.loads((folder / "environment.json").read_text())
    groups = json.loads(gzip.decompress((folder / "slices.json.gz").read_bytes()))
    with (folder / "windows.csv").open() as f:
        recorded = list(csv.DictReader(f))
    assert len(groups) == len(recorded)
    with gzip.open(folder / "frames.csv.gz", "rt") as f:
        log = csv.DictReader(f)
        for item, w in zip(groups, recorded):
            name = item["client"]
            seq = item["seq"]
            assert name == w["client"] and seq == int(w["seq"])
            origin = item["origin"] / meta["clients"][name]["rate"]
            previous = item["begin"]
            late_count = 0
            for i in range(item["lo"], item["hi"]):
                raw = next(log)
                assert raw.pop("client") == name and int(raw.pop("seq")) == seq
                r = {k: float(v) for k, v in raw.items()}
                assert i == r["i"]
                due = origin + r["due"] - (seq % 64) * 0.225 + 1.0 / 120
                stage = crossing(r, previous, due + 1.0 / 120)
                previous = r["returned"]
                if stage is None:
                    continue
                late_count += 1
                yield dict(
                    client=name,
                    seq=seq,
                    round=seq // 64 + 1,
                    piece=seq % 64,
                    i=i,
                    accepted=int(r["accepted"]),
                    action=int(r["action"]),
                    waited=int(r["waited"]),
                    crossing=stage,
                    arrive_ms=1000 * (r["arrive"] - due),
                    slot_ms=1000 * (r["begin"] - r["arrive"]),
                    returned_ms=1000 * (r["returned"] - due),
                    producer_start_ms=1000 * (r["app_start"] - due) if r["app_start"] else 0.0,
                    producer_ms=1000 * (r["app_end"] - r["app_start"]),
                    compositor_start_ms=1000 * (r["ca_start"] - due),
                    compositor_ms=1000 * (r["ca_end"] - r["ca_start"]),
                    finish_ms=1000 * (r["ca_end"] - due),
                )
            assert late_count == int(w["late"])
        assert next(log, None) is None


def check(folder, write=False, reference=None, guarded=None):
    report.verify(folder, reference=reference, guarded=guarded)
    rows = list(late(folder))
    if rows:
        table(folder / "overruns.csv", rows, write)
    counts = []
    for k in "SR":
        q = [r for r in rows if r["client"].upper() == k]
        c = Counter(r["crossing"] for r in q)
        counts.append(dict(arm=k, late=len(q), **{stage: c[stage] for stage in STAGES}))
        print(counts[-1])
        if q:
            print("Worst", max(q, key=lambda r: r["finish_ms"]))
    table(folder / "stages.csv", counts, write)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", nargs="*", type=Path)
    p.add_argument("--reference", type=Path)
    p.add_argument("--write", action="store_true")
    p.add_argument(
        "--guarded", action="store_true", help="Use the guarded movement handler and results."
    )
    args = p.parse_args()
    guarded = None
    if args.guarded:
        from surface.arrival.guarded import package as guarded

    here = guarded.HERE if guarded else report.HERE
    for folder in args.folders or (here / "m4", here / "m5"):
        check(folder.resolve(), args.write, args.reference, guarded)
