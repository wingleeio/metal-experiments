"""Exercise slot, lease and completion checks on damaged copies of the measured logs."""

import gzip
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from engine.lane import report


def test(folder, path, key, inputs, meter):
    original = folder / ("normal-1-" + key + ".log.gz")
    content = gzip.decompress(original.read_bytes()).decode().splitlines(keepends=True)
    names = content[1].strip().split(",")
    take = lambda i: dict(zip(names, content[i + 2].strip().split(",")))

    def verify(changes):
        rows = content.copy()
        if changes:
            row = {**take(2), **changes}
            rows[4] = ",".join(str(row[k]) for k in names) + "\n"
        path.write_bytes(gzip.compress("".join(rows).encode(), compresslevel=1, mtime=0))
        return report.check_log(
            path,
            dict(scenario="normal", arm=key, block=1),
            0,
            inputs,
            meter,
            [],
            [],
            method="M",
            painted=False,
            cpu_write=True,
        )

    result = verify({})
    assert result["gpu_ms"] == 0 and result["writes"] > 0
    b, c = take(1), take(2)
    assert float(b["until"]) > float(c["decision"])
    assert c["dest"] != b["dest"] and b["tick"] != c["tick"]
    rejected = 0
    for damage in (
        dict(dest=b["dest"]),
        dict(slot=0),
        dict(busy=1),
        dict(gpuStart=c["decision"], gpuEnd=c["submitted"]),
        dict(submitted=0),
        dict(until=c["submitted"]),
    ):
        try:
            verify(damage)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError(f"Accepted invalid shared image in {folder} {key} {damage}")
    return rejected


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    count = 0
    with TemporaryDirectory() as folder:
        for chip in ("m4", "m5"):
            source = HERE / chip
            tape = report.inputs(source)["normal"]
            samples = report.meter(source)
            for k in ("C", "R"):
                count += test(source, Path(folder) / "copy.log.gz", k, tape, samples)
    assert count == 24
    print("Rejected all", count, "damaged shared-memory records.")
