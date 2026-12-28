#!/usr/bin/env python3
"""Test trackpad momentum on the local display. Results stay on this Mac."""
import argparse
import csv
import datetime
import fcntl
import gzip
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(p, v):
    p.write_text(json.dumps(v, sort_keys=True, indent=2) + "\n")


def report(summary, meta, zipped):
    def fmt(key, scale=1, digits=2):
        x = summary.get(key)
        return "n/a" if x is None else f"{x*scale:.{digits}f}"

    with gzip.open(zipped, "rt") as f:
        rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
    visible = analyze.positive([r for r in rows if r["measured"] and r["commit"]])
    coast = [r for r in visible if int(r["event_flags"]) & 1]
    direct = [r for r in visible if int(r["event_flags"]) & 2 and not int(r["event_flags"]) & 1]
    lag = [abs((r["visual_offset"] - r["source_offset"] + 1536) % 3072 - 1536) for r in coast]
    subpixel = sum(abs(r["visual_offset"] - round(r["visual_offset"])) > 1 / 65536 for r in coast)
    lines = [
        f"{meta['positive']} positive presentation times of {meta['submitted']} submissions. {meta['zero']} zero and {meta['unknown']} unavailable.",
        f"Motion packets including warmup  {meta['inputs']}",
        f"Positive reports during direct precise input  {len(direct)}",
        f"Positive momentum reports  {len(coast)}    Fractional positions  {subpixel}",
    ]
    if lag:
        lines.append(
            f"Momentum distance behind the sampled position    P95 {analyze.quantile(lag,.95):.2f} px    Max {max(lag):.2f} px"
        )
        if visible[-1] is coast[-1]:
            lines.append(
                "Last visible momentum sample reached its input position."
                if lag[-1] < 1 / 65536
                else "Last visible sample was still moving or awaiting an update."
            )
    else:
        lines.append(
            "No precise momentum was observed after warmup. Flick with two fingers and lift off."
        )
    if direct:
        ages = [(r["actual"] - r["input"]) * 1000 for r in direct]
        lines.append(
            f"Direct input age at reported presentation    P95 {analyze.quantile(ages,.95):.2f} ms"
        )
    lines.extend(
        [
            f"Submission P99 {fmt('critical_us_99',1,0)} µs    GPU work P99 {fmt('gpu_us_99',.001,3)} ms",
            f"App CPU {fmt('cpu_pct_median')}% of one core    Footprint {fmt('phys_mib_median',1,1)} MiB",
            "The display link pauses between gestures. Gaps can include idle time and changes in refresh rate.",
            "These are drawable reports. Physical display latency is unmeasured.",
        ]
    )
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw", action="store_true", help="Use the original integer position for comparison."
    )
    p.add_argument(
        "--scripted",
        action="store_true",
        help="Repeat a synthetic two-pixel coast instead of reading gestures.",
    )
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--hz", type=int)
    p.add_argument("--seconds", type=float)
    p.add_argument(
        "--metal4", action="store_true", help="Use the Metal 4 backend on supported systems."
    )
    opts = p.parse_args()
    seconds = opts.seconds if opts.seconds is not None else (6 if opts.scripted else 30)
    if not 1 <= seconds <= 120:
        p.error("Choose 1 to 120 seconds.")
    exe = ROOT / "build/scroll"
    display = ROOT / "build/display"
    if not exe.is_file() or not display.is_file():
        raise SystemExit("Run ./build.sh and ./lab/build-tools.sh first.")
    out = ROOT / "results" if (ROOT / "REVISION").exists() else ROOT / "build/gestures"
    out.mkdir(parents=True, exist_ok=True)
    lock = (out / ".lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Another Glide test is running.")
    info = sp.check_output([display], text=True)
    screens = [x for x in info.splitlines() if " maxHz " in x]
    if not 0 <= opts.screen < len(screens):
        p.error("Select a connected screen starting at 0.\n" + info)
    line = screens[opts.screen]
    if " asleep 1 " in line:
        raise SystemExit("Wake the display before testing.")
    maximum = int(line.split(" maxHz ")[1].split()[0])
    current = float(line.split(" modeHz ")[1].split()[0])
    hz = opts.hz if opts.hz is not None else round(current or maximum)
    if not 30 <= hz <= min(maximum, 240):
        p.error(f"Choose a display rate between 30 and {min(maximum,240)} Hz.")
    mode = "retained" if opts.raw else "glide"
    source = "coast" if opts.scripted else "wheel"
    label = "raw" if opts.raw else "glide"
    trial = label + "-01"
    folder = Path(
        tempfile.mkdtemp(
            prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + label + "-", dir=out
        )
    )
    flags = [
        "--driver",
        "split",
        "--input",
        source,
        "--mode",
        mode,
        "--warmup",
        "2",
        "--seconds",
        str(seconds),
        "--screen",
        str(opts.screen),
        "--hz",
        str(hz),
    ]
    if opts.metal4:
        flags += ["--metal4"]
    print(
        f"{label.upper()}   {source}   {hz} Hz requested   {'Metal 4' if opts.metal4 else 'Classic Metal'}   {seconds:g} s after warmup"
    )
    print("Keep the lower-right window visible. Leave screen capture off.")
    if not opts.scripted:
        print(
            "After two seconds, flick over the list and lift your fingers. Let it settle before the next flick."
        )
    print("Saving to", folder, flush=True)
    env = dict(
        suite=source,
        schedule=[[label]],
        displays=info,
        macos=sp.check_output(["sw_vers", "-productVersion"], text=True).strip(),
        executable=sha(exe),
        shaders=sha(ROOT / "build/scroll.metallib"),
    )
    if (ROOT / "REVISION").is_file():
        env["revisions"] = (ROOT / "REVISION").read_text().splitlines()
    save(folder / "environment.json", env)
    path = folder / (trial + ".csv")
    r = sp.run([exe, "--csv", path, *flags], capture_output=True, text=True, timeout=seconds + 40)
    if r.stderr:
        print(r.stderr, file=sys.stderr)
    if not r.stdout.strip() or not path.exists():
        raise SystemExit(f"Measurement failed with status {r.returncode}. Check the display and GPU.")
    meta = json.loads(r.stdout)
    zipped = path.with_suffix(".csv.gz")
    zipped.write_bytes(gzip.compress(path.read_bytes(), compresslevel=4))
    path.unlink()
    meta.update(
        suite=source,
        trial=trial,
        label=label,
        iteration=1,
        args=flags,
        exit_status=r.returncode,
        windowserver_whole_run_pct=None,
        trace_sha256=sha(zipped),
    )
    save(folder / (trial + ".json"), meta)
    if r.returncode:
        raise SystemExit(
            "Incomplete test. Keep the panel on the same desktop and try again. Raw data retained."
        )
    s = analyze.process(folder)
    text = report(s[0], meta, zipped)
    (folder / "Report.txt").write_text(text)
    print("\n" + text)
    print("Saved", folder / "Report.txt")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Benchmark stopped.")
