"""Exercise the deadline verifier with damaged copies, leaving the captures alone."""

import gzip, json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.lane import report, meters


def validate():
    p = report.HERE / "m5"
    tape = report.inputs(p)["normal"]
    samples = report.meter(p)
    # First three offers have different ticks and the third arrives while
    # the second destination is leased. Form the cases from actual values.
    data = gzip.decompress((p / "normal-1-E.log.gz").read_bytes()).decode()
    lines = data.splitlines(keepends=True)
    keys = lines[1].strip().split(",")
    row = lambda i: dict(zip(keys, lines[i + 2].strip().split(",")))
    assert float(row(1)["until"]) > float(row(2)["decision"])
    assert row(1)["dest"] != row(2)["dest"]
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "trial.log.gz"

        def test(i, **updates):
            changed = lines.copy()
            fields = dict(row(i), **updates)
            changed[i + 2] = ",".join(str(fields[h]) for h in keys) + "\n"
            path.write_bytes(gzip.compress("".join(changed).encode(), mtime=0))
            return report.check_log(
                path, dict(scenario="normal", arm="E", block=1), 0, tape, samples, [], []
            )

        baseline = test(0)
        assert baseline["contact_missed"] == 0 and baseline["writes"] == 1455
        for i, update in (
            (0, dict(q=1)),
            (0, dict(packet=2)),
            (0, dict(source=1)),
            (0, dict(until=row(0)["submitted"])),
            (0, dict(gpuEnd=row(0)["gpuStart"])),
            (0, dict(entry="0.0")),
            (0, dict(busy=3)),
            (2, dict(dest=row(1)["dest"])),
        ):
            try:
                test(i, **update)
            except AssertionError:
                continue
            raise AssertionError(f"Invalid write passed at {i}: {update}")
        # Equality is on time. One microsecond beyond the lease is a miss.
        t0 = json.loads(lines[0])["zero"]
        due = t0 + int(row(0)["tick"]) * report.PERIOD + report.PERIOD
        for adjustment, miss in ((-1e-6, 0), (0, 0), (1e-6, 1)):
            assert test(0, gpuEnd=repr(due + adjustment))["contact_missed"] == miss


def channels():
    control = []
    for i in range(1, 9):
        for k in "ABCD" if i % 2 else "DCBA":
            control.append(
                dict(
                    arm=k,
                    block=i,
                    scenario="normal",
                    energy_seconds=1,
                    gpu_mw=7 if k == "A" else 1,
                    alt_gpu_mw=10 if k == "A" or i % 2 else 9,
                )
            )
    primary, alternate = meters.energy(control, ("AB",))
    assert primary["passed"] and primary["lower"] == 8
    assert not alternate["passed"] and alternate["lower"] == 4
    del control[0]["alt_gpu_mw"]
    assert not list(meters.energy(control, ("AB",)))[1]["passed"]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    validate()
    channels()
    print("Rejected eight damaged traces. Verified deadline boundaries and independent GPU counters.")
