"""Check one backing per moving group. Runs in the portable kit or on saved results."""

from __future__ import annotations
import csv, gzip, hashlib, io, json, os, platform, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONTROL = "03s"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def layers(tag):
    n, parts = int(tag[0]), int(tag[1])
    if not n:
        return 4
    return (parts + 1) * (n if tag[2] == "c" else 2 * n + 1)


def stats(data, wanted, scale, tag, name, reference=None):
    assert len(data) == len(wanted) > 0
    bad = []
    whole = changed = stopped = reverse = new = 0
    peak = 0.0
    worst = error = 0
    for i, (pair, row) in enumerate(zip(wanted, data)):
        q = int(row["q16"])
        assert int(row["i"]) == i and pair == q and 0 <= q < 3072 * 65536
        assert len(bytes.fromhex(row["sha256"])) == 32
        den = int(row["denominator"])
        diff = int(row["different"])
        err = int(row["max_error"])
        assert 0 <= err <= 255 and den > 0 and 0 <= diff <= 1531 * 961 * 4 and bool(err) == bool(diff)
        fraction = q & 65535
        pos = int(row["numerator"]) / den
        drift = abs(pos - fraction / 65536)
        peak = max(peak, drift)
        whole += not fraction
        if fraction:
            error = max(error, err)
        else:
            worst = max(worst, err)
        failed = drift > 0.004 or err > int(bool(fraction))
        if reference is not None:
            old = reference[i]
            assert int(old["q16"]) == q
            changed += row["sha256"] != old["sha256"]
            if i:
                move = row["sha256"] != data[i - 1]["sha256"]
                before = old["sha256"] != reference[i - 1]["sha256"]
                if q != prev:
                    step = (((q - prev) / 65536 + 1536) % 3072) - 1536
                    real = (((q >> 16) + pos - last + 1536) % 3072) - 1536
                    lost = before and not move
                    backwards = real * step < 0 and abs(real) > 0.004
                    stopped += lost
                    reverse += backwards
                    failed |= lost or backwards
                else:
                    new += move and not before
            prev = q
            last = (q >> 16) + pos
        if failed:
            bad.append(q)
    return dict(
        layout=tag,
        layers=layers(tag),
        test=name,
        scale=scale,
        count=len(data),
        integer=whole,
        whole_error=worst,
        fractional_error=error,
        peak_px=peak,
        altered=changed,
        stopped=stopped,
        reverse=reverse,
        extra=new,
        failures=len(bad),
        first=bad[0] if bad else -1,
    )


def study(folder, jobs, collect=False):
    if not __debug__:
        raise RuntimeError("Use assertions.")
    path = folder / "environment.json"
    if collect:
        folder.mkdir(parents=True, exist_ok=False)
        meta = dict(
            machine=subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip(),
            os=platform.mac_ver()[0],
            kit=digest((HERE / "KIT.sha256").read_bytes()),
            client=digest((HERE / "build/paired/test").read_bytes()),
            results={},
        )
    else:
        meta = json.loads(path.read_text())
    logs = []
    refs = {}

    def check(tag, scale, name):
        key = f"{tag}-{scale}-{name}"
        dest = folder / (key + ".csv.gz")
        payload, wanted = jobs[name]
        if collect:
            run = subprocess.run(
                [HERE / "build/paired/test", "R", str(scale), tag],
                input=payload,
                capture_output=True,
                env={**os.environ, "MTL_DEBUG_LAYER": "1"},
                cwd=HERE,
                timeout=450,
            )
            if run.returncode:
                sys.stderr.buffer.write(run.stderr)
                run.check_returncode()
            info = [s for s in run.stderr.decode().splitlines() if s.startswith(("width ", "layers "))]
            assert len(info) == 2 and info[1] == f"layers {layers(tag)}"
            dest.write_bytes(gzip.compress(run.stdout, mtime=0))
        else:
            info = meta["results"][key]["info"]
        blob = dest.read_bytes()
        content = list(csv.DictReader(io.StringIO(gzip.decompress(blob).decode())))
        ref = refs.get((scale, name))
        r = stats(content, wanted, scale, tag, name, ref)
        if tag == CONTROL:
            refs[scale, name] = content
        result = dict(info=info, input=digest(payload), sha256=digest(blob), **r)
        if collect:
            meta["results"][key] = result
            path.write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n")
            print(
                key, r["count"], "images", r["failures"], "failures", round(r["peak_px"], 6), flush=True
            )
        else:
            assert meta["results"][key] == result
        logs.append(r)
        return not r["failures"]

    options = [f"{n}{j}{kind}" for n in [2, 4] for kind in "cs" for j in range(1, 4)]
    eligible = {k: check(k, 2, "probe") for k in options}
    sweeps = dict.fromkeys(("whole", "fraction"))
    motion = [name for name in jobs if name not in sweeps and name != "probe"]
    winners = {}
    for n in ("2", "4"):
        for tag in sorted((k for k in options if k[0] == n and eligible[k]), key=layers):
            if not all(check(tag, s, name) for s in (2, 1) for name in sweeps):
                continue
            if not refs:
                assert all(check(CONTROL, s, name) for s in (2, 1) for name in motion)
            if all(check(tag, s, name) for s in (2, 1) for name in motion):
                winners[n] = tag
                break
    assert len(meta["results"]) == len(logs)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=logs[0].keys())
    writer.writeheader()
    writer.writerows(logs)
    table = folder / "summary.csv"
    if collect:
        table.write_bytes(buf.getvalue().encode())
    else:
        assert table.read_bytes() == buf.getvalue().encode()
    print(meta["machine"], len(logs), "batches", sum(t["count"] for t in logs), "images", winners)
    return winners


def load_jobs():
    jobs = {}
    for name in (HERE / "schedule.txt").read_text().splitlines():
        payload = (HERE / "jobs" / (name + ".txt")).read_bytes()
        q = list(map(int, (HERE / "jobs" / (name + ".q16")).read_text().splitlines()))
        jobs[name] = (payload, q)
    return jobs


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Run Check.command with a fresh output directory.")
    study(Path(sys.argv[1]).resolve(), load_jobs(), True)
