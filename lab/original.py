"""Launch the published renderer and analyze its own Metal feedback."""

import argparse
import datetime
import fcntl
from pathlib import Path
import re, subprocess as sp, tempfile
from manual import ROOT, analyze, measure, save, sha


def describe(summary, is_wheel, inputs):
    lines = []
    for s in summary:

        def val(k, unit="", factor=1, digits=2):
            n = s.get(k)
            return "n/a" if n is None else f"{n * factor:.{digits}f}{unit}"

        lines.append(
            {
                "main": "Stall on the input thread",
                "worker": "Stall on a worker",
                "wheel": "Trackpad or wheel",
            }[s["label"]]
        )
        lines.append(
            f"  {s['positive']} of {s['submitted']} submissions reported a positive presentation time. {s['zero']} reported zero."
        )
        if not is_wheel:
            lines.append(
                f"  Repeated positions  {s['unchanged_steps']} of {s['adjacent_steps']} adjacent steps ({val('unchanged_step_pct', '%')})"
            )
            lines.append(
                f"  Positive reports/s  {val('shown_hz')}    Skipped submissions  {s['skipped_count']}"
            )
        else:
            lines.append(f"  Scroll events including warmup  {inputs}")
        if s["positive"] and (not is_wheel or inputs):
            lines.append(f"  P95 input age  {val('input_to_shown_us_95', ' ms', 0.001)}")
        elif is_wheel:
            lines.append(
                "  No scroll motion was confirmed during measurement. Retry and scroll over the list after warmup."
            )
        lines.append(
            f"  P99 CPU submission  {val('critical_us_99', ' µs', 1, 0)}    P99 GPU work  {val('gpu_us_99', ' ms', 0.001, 3)}"
        )
        lines.append(
            f"  App CPU  {val('cpu_pct_median', '%')} of one core    Process footprint  {val('phys_mib_median', ' MiB', 1, 1)}"
        )
        if s.get("paired_stage_samples") is not None:
            lines.append(
                f"  Metal stage timestamps  {s['paired_stage_samples']} passes    Fragment P99  {val('fragment_us_99', ' µs', 1, 0)}"
            )
        lines.append("")
    if not is_wheel:
        lines.append("Repeated positions count positive reports about one requested refresh apart.")
        lines.append("A gap in reports and a repeated position are different measurements.")
    else:
        lines.append("The renderer pauses between gestures. Idle gaps are expected.")
    lines.append(
        "Input age ends at the reported presentation timestamp. Physical display latency is unmeasured."
    )
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", choices=["wheel", "compare"])
    parser.add_argument("--screen", type=int, default=0)
    parser.add_argument("--hz", type=int, help="Override the preferred rate in Hz")
    parser.add_argument("--seconds", type=float, help="Measured seconds per trial")
    extras = parser.add_mutually_exclusive_group()
    extras.add_argument("--metal4", action="store_true")
    extras.add_argument(
        "--counters", action="store_true", help="Record Metal vertex and fragment timestamps"
    )
    args = parser.parse_args()
    wheel = args.test == "wheel"
    duration = args.seconds if args.seconds is not None else (30 if wheel else 6)
    if not 1 <= duration <= 120:
        parser.error("Choose 1 to 120 seconds.")
    results = ROOT / "results" if (ROOT / "REVISION").is_file() else ROOT / "build/gestures"
    results.mkdir(exist_ok=True, parents=True)
    lock = (results / ".lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Another test is running. Wait for it to finish.")
    if not all((ROOT / "build" / k).is_file() for k in ("scroll", "display")):
        raise SystemExit("Run ./build.sh and ./lab/build-tools.sh first.")
    info = sp.check_output([ROOT / "build/display"], text=True)
    screens = [x for x in info.splitlines() if " maxHz " in x]
    if not 0 <= args.screen < len(screens):
        raise SystemExit("Select a connected screen starting at 0.\n" + info)
    line = screens[args.screen]
    if " asleep 1 " in line:
        raise SystemExit("Wake the display before testing.")
    maximum = int(line.split(" maxHz ")[1].split()[0])
    current = float(line.split(" modeHz ")[1].split()[0])
    hz = args.hz if args.hz is not None else round(current or maximum)
    if not 30 <= hz <= min(maximum, 240):
        parser.error(f"Choose a rate supported by this display (30 to {min(maximum, 240)} Hz).")
    periods = re.search(r"minInterval (\S+) maxInterval (\S+)", line)
    variable = periods and periods[1] != periods[2]
    print(info.rstrip())
    print(f"Screen {args.screen}   {hz} Hz requested   {'Metal 4' if args.metal4 else 'Classic Metal'}")
    if variable:
        print("Variable refresh is available. Rate-based gap estimates assume a fixed cadence.")
    run = Path(
        tempfile.mkdtemp(
            prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + args.test + "-", dir=results
        )
    )
    print("Results in", run, flush=True)
    if wheel:
        print(
            f"Scroll over the lower-right list with two fingers. Try changing direction. Test duration {duration:g} s.",
            flush=True,
        )
        schedule = [["wheel"]]
    else:
        print(
            "Keep the panel visible. Synthetic scrolling with 50 ms stalls eight times a second.",
            flush=True,
        )
        schedule = [["main", "worker"], ["worker", "main"]]
    exe = ROOT / "build/scroll"
    env = dict(
        suite=args.test,
        schedule=schedule,
        displays=info,
        requested_hz=hz,
        macos=sp.check_output(["sw_vers", "-productVersion"], text=True).strip(),
        executable=sha(exe),
        shaders=sha(ROOT / "build/scroll.metallib"),
    )
    if (ROOT / "REVISION").is_file():
        env["revisions"] = (ROOT / "REVISION").read_text().splitlines()
    save(run / "environment.json", env)
    for iteration, pair in enumerate(schedule, 1):
        for label in pair:
            flags = [
                "--seconds",
                str(duration),
                "--warmup",
                "1.5",
                "--screen",
                str(args.screen),
                "--hz",
                str(hz),
                "--driver",
                "split",
                "--input",
                "wheel" if wheel else "tape",
            ]
            if not wheel:
                flags += ["--document", label, "--stall", "50"]
                print(
                    f"Trial {iteration} · stall on {'the input thread' if label == 'main' else 'a worker'}",
                    flush=True,
                )
            if args.metal4:
                flags.append("--metal4")
            if args.counters:
                flags.append("--counters")
            m, _ = measure(run, exe, args.test, label, flags, iteration)
    summary = analyze.process(run)
    report = describe(summary, wheel, m["inputs"])
    if variable:
        report += "Variable refresh is available. Gaps relative to the requested rate can include refresh changes.\n"
    (run / "Report.txt").write_text(report)
    print("\n" + report)
    print("Saved", run / "Report.txt")
    if wheel and m["callbacks"]:
        import view

        view.build([run / "wheel-01.json"], run / "Trace.html")
        print("Inspect", run / "Trace.html")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Benchmark stopped.")
