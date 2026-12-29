"""Find where each requested image first ran out of time. Run after report.py."""

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PERIOD = 1.0 / 120


def inspect(path, expected, rows):
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    header, records = gzip.decompress(raw).decode().split("\n", 1)
    writes, rest = records.split("CALLBACKS\n")
    requests, events = rest.split("EVENTS\n")

    def read(text):
        return csv.DictReader(io.StringIO(text))

    meta = json.loads(header)
    arrivals = {int(e["id"]): float(e["begin"]) for e in read(events)}
    final = {int(t["tick"]): int(t["packet"]) for t in read(requests)}
    wanted = {(int(v["tick"]), int(v["packet"])): v for v in rows}
    assert len(wanted) == len(rows) and len(final) == 1215
    slots = [0.0, 0.0]
    for w in read(writes):
        tick, packet = int(w["tick"]), int(w["packet"])
        entry, decide, submit, start, end = [
            float(w[k]) for k in ("entry", "decision", "submitted", "gpuStart", "gpuEnd")
        ]
        slot, busy = int(w["slot"]), int(w["busy"])
        due = meta["zero"] + tick * PERIOD
        limit = due + PERIOD
        active = sum(t > decide for t in slots)
        if slot < 2:
            assert submit and end
            slots[slot] = end
        elif submit:
            assert meta["arm"] in "CR" and not (busy or start or end)
        else:
            assert not (submit or start or end)
        if final[tick] != packet:
            continue
        if submit and max(end, submit) <= limit:
            assert (tick, packet) not in wanted
            continue
        row = wanted.pop((tick, packet))
        assert row["arm"] == meta["arm"]
        if arrivals[packet] >= limit:
            stage = "input"
        elif entry >= limit:
            stage = "entry"
        elif decide >= limit:
            stage = "admission"
        elif not submit:
            stage = "slots" if busy == 2 else "leases"
        elif submit > limit:
            stage = "return"
        elif start >= limit:
            stage = "queue"
        else:
            assert end > limit
            stage = "gpu"

        def us(t):
            return round((t - due) * 1e6, 3) if t else ""

        assert abs(us(entry) - float(row["write_us"])) < 0.002
        yield dict(
            **{k: row[k] for k in ("scenario", "block", "arm", "tick", "packet", "direct")},
            stage=stage,
            busy=busy,
            previous_gpu_active=active,
            input_us=us(arrivals[packet]),
            entry_us=us(entry),
            decision_us=us(decide),
            return_us=us(submit),
            start_us=us(start),
            end_us=us(end),
        )
    assert not wanted


def check(folder, write):
    meta = json.loads((folder / "environment.json").read_text())
    with (folder / "late.csv").open() as f:
        lost = [v for v in csv.DictReader(f) if int(v["miss"])]
    details = []
    for scenario, block, _, arm in meta["schedule"]:
        rows = [r for r in lost if (r["scenario"], int(r["block"]), r["arm"]) == (scenario, block, arm)]
        tag = f"{scenario}-{block}-{arm}"
        details.extend(inspect(folder / (tag + ".log.gz"), meta["logs"][tag], rows))
    assert len(details) == len(lost)
    with (folder / "summary.csv").open() as f:
        for r in csv.DictReader(f):
            here = [v for v in details if (v["arm"], v["scenario"]) == (r["arm"], r["scenario"])]
            assert len(here) == int(r["missed"])
            assert sum(int(v["direct"]) for v in here) == int(r["contact_missed"])
            print(
                folder.name, r["scenario"], r["arm"], len(here), dict(Counter(v["stage"] for v in here))
            )
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        "scenario block arm tick packet direct stage busy previous_gpu_active input_us entry_us decision_us return_us start_us end_us".split(),
    )
    writer.writeheader()
    writer.writerows(details)
    data = buf.getvalue().encode()
    output = folder / "misses.csv"
    if write:
        output.write_bytes(data)
    assert output.read_bytes() == data


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("folder", type=Path, nargs="?", default=HERE / "m5")
    args.add_argument("--write", action="store_true")
    a = args.parse_args()
    check(a.folder, a.write)
