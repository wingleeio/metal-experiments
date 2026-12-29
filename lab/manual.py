#!/usr/bin/env python3
"""Test trackpad momentum on the local display. Results stay on this Mac."""

from contextlib import contextmanager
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
        return "n/a" if x is None else f"{x * scale:.{digits}f}"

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
    edge = bool(meta.get("edge_width"))
    if edge:
        lines.append(
            "Only the synchronized left column has presentation timestamps. The page moves in the same Core Animation transaction."
        )
        lines.append(
            f"One-time Metal paint {meta['cache_gpu_us']:.1f} µs    Shared image {meta['ca_image_bytes'] / 2**20:.2f} MiB    No app command buffers for motion"
        )
    if "cache_columns" in meta:
        lines.append(
            f"Stored columns {meta['cache_columns']} of {meta['width']}    Compressed regions {meta['cache_regions']} of {meta['cache_limit']} allowed"
        )
    seconds = meta["end"] - meta["start"]
    if meta.get("process_energy_nj"):
        lines.append(
            f"Process energy estimate over measurement    {meta['process_energy_nj'] * 1e-6 / seconds:.1f} mW"
        )
    if "deferred_samples" in meta:
        lines.append(
            f"Previous positions used to preserve cadence {meta['deferred_samples']}    Packets accepted after callback return {meta['late_samples']}    Both include warmup"
        )

    calls = [r for r in rows if r["measured"] and r["commit"]]
    if visible:
        cpu = meta["cpu_pct"] * 1e4 * seconds
        gpu = sum(r["gpu_end"] - r["gpu_start"] for r in calls) * 1e6
        gpu_cost = "Compositor GPU time unmeasured" if edge else f"GPU {gpu / len(visible):.1f} µs"
        lines.append(
            f"Cost per positive report including unsuccessful work    App CPU {cpu / len(visible):.1f} µs    {gpu_cost}"
        )
        lines.append(
            f"App CPU over the full measured interval    {cpu / 1000:.2f} ms"
            + ("" if edge else f"    Total app GPU duration {gpu / 1000:.2f} ms")
        )
    if meta.get("peak_bytes"):
        lines.append(
            f"Process peak {meta['peak_bytes'] / 2**20:.1f} MiB    End {meta['phys_end'] / 2**20:.1f} MiB    Scene resources {meta['content_resources'] / 1024:.2f} KiB"
        )
    if meta.get("producer_times"):
        spans = meta["producer_times"]
        waits = [(wake - start) * 1000 for _, start, wake, _ in spans]
        times = [(end - wake) * 1e6 for _, _, wake, end in spans]
        lines.append(
            f"Document revisions {len(spans)}    Skipped {meta['producer_skips']}    Median stall {analyze.quantile(waits, 0.5):.1f} ms    Median preparation {analyze.quantile(times, 0.5):.1f} µs"
        )
    if "retirements" in meta:
        lines.append(
            f"Idle queue replacements {meta['retirements']}    Failures {meta['retire_failed']}"
        )
    if meta.get("power"):
        power = meta["power"]
        info = "    ".join(
            f"{name} {power[key]:.0f} mW"
            for key, name in (("gpu_mw", "GPU"), ("cpu_mw", "CPU"), ("dram_mw", "DRAM"))
            if key in power
        )
        lines.append(f"Whole-device models    {info}    Sample coverage {power['energy_coverage']:.1%}")
        if visible:
            gpu_uj = power["gpu_mw"] * seconds * 1000 / len(visible)
            lines.append(f"Whole-GPU estimate per positive report    {gpu_uj:.0f} µJ")
        lines.append("Power includes other apps and WindowServer. It cannot isolate the renderer.")
    elif "power" in meta:
        lines.append("Power unavailable or insufficient sample coverage. Timing results are retained.")
    if lag:
        lines.append(
            f"Distance from the sampled position    P95 {analyze.quantile(lag, 0.95):.2f} px    Max {max(lag):.2f} px"
        )
        if visible[-1] is coast[-1]:
            lines.append(
                "Last visible momentum sample reached its input position."
                if lag[-1] < 1 / 65536
                else "Last visible sample was still moving or awaiting an update."
            )
    else:
        lines.append("No precise momentum was observed after warmup.")
    if direct:
        ages = [(r["actual"] - r["input"]) * 1000 for r in direct]
        lines.append(
            f"Direct input age at reported presentation    P95 {analyze.quantile(ages, 0.95):.2f} ms"
        )
    if "demand" in meta["args"]:
        lines.append(f"Worker drawable acquisition P99 {fmt('fetch_us_99', 0.001, 3)} ms")
    lines.extend(
        [
            f"Callback through submission P99 {fmt('critical_us_99', 1, 0)} µs"
            + ("" if edge else f"    GPU work P99 {fmt('gpu_us_99', 0.001, 3)} ms"),
            f"App CPU {fmt('cpu_pct_median')}% of one core    Footprint {fmt('phys_mib_median', 1, 1)} MiB",
            "Worker acquisition has no presentation deadline. Gaps can include time waiting for a drawable."
            if "demand" in meta["args"]
            else "The display link pauses between gestures. Gaps can include idle time and changes in refresh rate.",
            "These are drawable reports. Physical display latency is unmeasured.",
        ]
    )
    return "\n".join(lines) + "\n"


def measure(folder, exe, source, label, flags, iteration=1):
    trial = f"{label}-{iteration:02d}"
    path = folder / (trial + ".csv")
    seconds = float(analyze.arg(flags, "--seconds", 30))
    if "--replay-motion" in flags:
        initial = sha(folder / "motion.csv")
    r = sp.run([exe, "--csv", path, *flags], capture_output=True, text=True, timeout=seconds + 40)
    if r.stderr:
        print(r.stderr, file=sys.stderr)
    if not r.stdout.strip() or not path.exists():
        raise SystemExit(f"Measurement failed with status {r.returncode}. Check the display and GPU.")
    meta = json.loads(r.stdout)
    if "--record-motion" in flags or "--replay-motion" in flags:
        if not (folder / "motion.csv").is_file():
            raise SystemExit("Motion file is unavailable.")
        meta["motion_sha256"] = sha(folder / "motion.csv")
        if "--replay-motion" in flags and initial != meta["motion_sha256"]:
            raise SystemExit("Motion changed while the run was active.")
        flags = ["motion.csv" if x == str(folder / "motion.csv") else x for x in flags]
    if "--wheel-fields" in flags:
        fields = folder / "fields.csv"
        meta["fields_sha256"] = sha(fields)
        flags = ["fields.csv" if x == str(fields) else x for x in flags]
    zipped = path.with_suffix(".csv.gz")
    zipped.write_bytes(gzip.compress(path.read_bytes(), compresslevel=4))
    path.unlink()
    meta.update(
        suite=source,
        trial=trial,
        label=label,
        iteration=iteration,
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
    return meta, zipped


def measured_trial(folder, exe, source, label, flags, use_meter, iteration=1):
    if not use_meter:
        return measure(folder, exe, source, label, flags, iteration)
    from score import power

    name = label if iteration == 1 else f"{label}-{iteration:02}"
    path = folder / (name + ".energy.csv")
    meter = ROOT / "build/energy"
    if not meter.is_file():
        raise SystemExit("Build the optional meter with ./lab/build-tools.sh or the kit's ./link.sh.")
    with path.open("x") as out:
        sampler = sp.Popen([meter], stdout=out)
        try:
            m, zipped = measure(folder, exe, source, label, flags, iteration)
        finally:
            sampler.terminate()
            status = sampler.wait(timeout=8)
    m["power"] = {}
    m["meter_status"] = status
    m["meter_sha256"] = sha(meter)
    m["energy_sha256"] = sha(path)
    if not status:
        try:
            with path.open() as stream:
                readings = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(stream)]
            result = power(readings, m["start"], m["end"])
            if "gpu_mw" in result:
                m["power"] = result
        except (ValueError, KeyError):
            pass
    save(folder / (m["trial"] + ".json"), m)
    return m, zipped


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--raw", action="store_true", help="Use the original integer position for comparison."
    )
    p.add_argument("--floor", action="store_true", help=argparse.SUPPRESS)
    p.add_argument(
        "--smooth",
        action="store_true",
        help="Use indexed Metal with contact timing and a fractional stop.",
    )
    p.add_argument(
        "--surface",
        action="store_true",
        help="Move cached Metal content with Core Animation. A synchronized column reports timing.",
    )
    p.add_argument(
        "--center",
        action="store_true",
        help="Restore compressed areas with contentsCenter. Requires --bands.",
    )
    p.add_argument(
        "--bands",
        type=int,
        choices=(2, 4),
        help="Use up to 2 or 4 collapsed areas on the retained Metal page. Replay compares an uncompressed page.",
    )
    p.add_argument(
        "--power",
        action="store_true",
        help="Sample whole-device models locally using an optional, undocumented macOS interface.",
    )
    p.add_argument("--cards", action="store_true", help="Use the denser card layout.")
    p.add_argument(
        "--retire-ms",
        type=int,
        help="Replace the queue after confirmed idle for this many milliseconds.",
    )
    p.add_argument(
        "--submit-on-worker",
        action="store_true",
        help="Encode on the same worker that acquires a drawable. Requires --on-demand.",
    )
    p.add_argument(
        "--reuse-first", action="store_true", help="Prefer the first free allocator in Metal 4."
    )
    kind = p.add_mutually_exclusive_group()
    kind.add_argument(
        "--inspect-input",
        action="store_true",
        help="Compare AppKit and CG fields inside this view. Real wheel input only.",
    )
    kind.add_argument(
        "--bench",
        action="store_true",
        help="Replay a bundled sequence with steady contact, momentum and reversal.",
    )
    kind.add_argument(
        "--record-compare",
        action="store_true",
        help="Record vertical motion here, then replay the same input for each path.",
    )
    kind.add_argument(
        "--replay", type=Path, help="Repeat the comparison using an existing local motion.csv."
    )
    kind.add_argument(
        "--compare",
        action="store_true",
        help="Compare the reference and candidate with scripted AppKit flicks.",
    )
    kind.add_argument(
        "--scripted",
        action="store_true",
        help="Repeat a synthetic two-pixel coast instead of reading gestures.",
    )
    p.add_argument(
        "--tile",
        action="store_true",
        help="Static Smooth only. Compare the 32 × 8 Metal 4 kernel with the original map.",
    )
    p.add_argument(
        "--on-demand",
        type=int,
        nargs="?",
        const=2,
        choices=[2, 3],
        help="Pace a 120 Hz coast by worker acquisition with 2 or 3 drawables. In comparisons add a separate worker launch.",
    )
    p.add_argument(
        "--step-clock",
        action="store_true",
        help="Use one step per accepted worker submission at the explicit end of momentum. Requires Smooth and --on-demand.",
    )
    p.add_argument("--screen", type=int, default=0)
    p.add_argument("--hz", type=int)
    p.add_argument("--seconds", type=float)
    p.add_argument(
        "--filter",
        choices=["paced", "settle", "extend", "finish", "taper", "adaptive", "damped", "four", "seven"],
        help="Motion filter used only during momentum.",
    )
    p.add_argument(
        "--mode",
        choices=[
            "glide",
            "glide-trim",
            "glide-linear",
            "glide-compact",
            "glide-spans",
            "glide-batches",
            "glide-lookup",
            "glide-map",
            "glide-pair",
        ],
        help="Fractional-pixel shader variant.",
    )
    backend = p.add_mutually_exclusive_group()
    backend.add_argument("--classic", action="store_true", help="Use the classic Metal backend.")
    backend.add_argument(
        "--metal4", action="store_true", help="Use the Metal 4 backend on supported systems."
    )
    p.add_argument(
        "--rounds",
        type=int,
        choices=[1, 2, 4, 6],
        default=1,
        help="Repeat the Smooth replay in alternating order. Record only once.",
    )
    p.add_argument(
        "--against-glide",
        action="store_true",
        help="Limit a Smooth replay to Glide and the selected candidate.",
    )
    p.add_argument(
        "--update-stall",
        type=int,
        choices=(0, 5, 10, 20, 50),
        metavar="MS",
        help="Update list colors 10 times/s on a document worker. Inject 0, 5, 10, 20 or 50 ms of sleep.",
    )
    opts = p.parse_args()
    if opts.center and not opts.bands:
        p.error("--center requires --bands 2 or --bands 4.")
    if opts.bands:
        opts.surface = True
        if opts.filter and opts.filter not in ("extend", "taper"):
            p.error("--bands accepts the extend or taper filter.")
        opts.filter = opts.filter or "taper"
    opts.smooth |= opts.surface
    opts.filter = opts.filter or ("extend" if opts.smooth else "paced")
    if opts.smooth:
        if (
            opts.floor
            or opts.raw
            or opts.mode
            or opts.reuse_first
            or opts.filter not in {"settle", "extend", "finish", "taper", "paced"}
        ):
            p.error("Use Glide.command for separate renderer, filter and queue options.")
        if opts.surface and (opts.on_demand or opts.retire_ms):
            p.error("The retained surface does not use a presentation command queue.")
        if opts.on_demand and (opts.filter == "paced" or opts.retire_ms):
            p.error("Use settle or extend for this worker and omit idle retirement.")
        if opts.on_demand:
            opts.submit_on_worker = True
        if opts.surface and (opts.metal4 or opts.classic):
            p.error("The surface uses a one-time classic compute pass. Omit the API override.")

    if opts.tile and (
        not opts.smooth
        or opts.surface
        or opts.on_demand
        or opts.classic
        or opts.against_glide
        or opts.update_stall is not None
        or opts.filter not in ("extend", "taper")
    ):
        p.error("--tile requires static Smooth with Metal 4 and the extend or taper filter.")
    if opts.filter in ("finish", "taper") and (opts.surface or opts.on_demand) and not opts.bands:
        p.error(f"--filter {opts.filter} uses the split display-link driver.")

    if opts.inspect_input and opts.raw:
        p.error("Use a fractional renderer for input comparisons.")
    if opts.bench and opts.seconds is None:
        opts.seconds = 12.5
    if opts.floor and opts.raw:
        p.error("Floor compares against paced Glide. Use Glide.command --raw for integer positions.")
    if opts.retire_ms is not None and not 100 <= opts.retire_ms <= 60000:
        p.error("Choose an idle timeout from 100 to 60000 ms.")
    if opts.submit_on_worker and not opts.on_demand:
        p.error("--submit-on-worker requires --on-demand.")
    if opts.reuse_first and opts.raw:
        p.error("--reuse-first needs a fractional renderer.")
    if opts.mode is None:
        opts.mode = "glide-spans" if opts.floor else "glide-linear"
    if opts.mode in ("glide-lookup", "glide-map", "glide-pair"):
        # Preserve the previous compute path unless --metal4 is explicit.
        opts.classic = not opts.metal4
    if opts.bench:
        opts.replay = ROOT / "lab/fixtures/continuous.csv"
    personal = opts.record_compare or bool(opts.replay)
    if (opts.rounds > 1 or opts.against_glide) and not (opts.smooth and personal):
        p.error("Use Smooth.command with --bench, --record-compare or --replay for paired rounds.")
    if opts.update_stall is not None and (
        not opts.smooth
        or opts.against_glide
        or opts.on_demand
        or opts.surface
        or opts.retire_ms
        or opts.cards
        or opts.filter != "extend"
        or opts.compare
        or opts.inspect_input
        or opts.scripted
    ):
        p.error(
            "Use Smooth.command --update-stall MS with the list in interactive, record, replay or benchmark mode."
        )
    if opts.step_clock and (
        not opts.smooth or not opts.on_demand or opts.filter != "extend" or opts.against_glide
    ):
        p.error(
            "--step-clock requires Smooth, --on-demand and the extend filter. Compare to the same worker."
        )
    if opts.against_glide and opts.surface:
        p.error("Edge feedback is outside the paired whole-window comparison.")
    seconds = (
        opts.seconds
        if opts.seconds is not None
        else (8 if opts.compare or personal else 6 if opts.scripted else 30)
    )
    if not 1 <= seconds <= 120:
        p.error("Choose 1 to 120 seconds.")
    exe = ROOT / "build/scroll"
    display = ROOT / "build/display"
    if not exe.is_file() or not display.is_file():
        raise SystemExit("Run ./build.sh and ./lab/build-tools.sh first.")
    if opts.step_clock and not all(
        (ROOT / "build/steps" / p).is_file() for p in ("scroll", "scroll.metallib")
    ):
        raise SystemExit("Build the experimental worker with ./surface/steps/application.sh first.")
    if opts.bands and not all(
        (ROOT / "build/bands" / p).is_file() for p in ("scroll", "scroll.metallib")
    ):
        raise SystemExit(
            "Build the retained page with ./surface/tile/build.sh and ./surface/bands/application.sh first."
        )
    if opts.tile and not all(
        (ROOT / "build/tile" / p).is_file() for p in ("scroll", "scroll.metallib")
    ):
        raise SystemExit("Build the selected kernel with ./surface/tile/application.sh first.")
    out = ROOT / "results" if (ROOT / "REVISION").exists() else ROOT / "build/gestures"
    out.mkdir(parents=True, exist_ok=True)
    with trial_lock(out):
        execute(p, opts, personal, seconds, exe, display, out)


@contextmanager
def trial_lock(out):
    with (out / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another scroll test is running.")
        yield


def execute(p, opts, personal, seconds, exe, display, out):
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
        p.error(f"Choose a display rate between 30 and {min(maximum, 240)} Hz.")
    source = "local" if personal else "flick" if opts.compare else "coast" if opts.scripted else "wheel"
    labels = ["raw", "glide"] if opts.compare or personal else ["raw" if opts.raw else "glide"]
    if opts.smooth:
        primary = {"extend": "extended", "finish": "finish", "taper": "taper"}.get(opts.filter, "map")
        labels = ["surface" if opts.surface else primary]
        if opts.compare or personal:
            labels = ["raw", "glide", "map"]
            if opts.filter == "extend":
                labels.append("extended")
            labels.append("surface")
            if opts.filter in ("finish", "taper"):
                labels = ["extended", primary]
    if opts.bands:
        compressed = "center" if opts.center else "bands"
        labels = ["page", compressed] if personal or opts.compare else [compressed]
    if opts.tile:
        primary = "taper" if opts.filter == "taper" else "direct"
        labels = (
            ["extended", "direct"] + (["taper"] if primary == "taper" else [])
            if personal or opts.compare
            else [primary]
        )
    if opts.floor:
        labels = ["glide", "floor"] if opts.compare or personal else ["floor"]
    if opts.on_demand:
        if hz != 120 or (not opts.smooth and opts.filter != "paced") or opts.raw:
            p.error(
                "--on-demand requires 120 Hz and a compatible paced filter. Use --compare for the raw control."
            )
        if personal or opts.compare:
            labels.append("worker")
        else:
            labels = ["worker"]
    if opts.step_clock:
        labels = ["worker", "step"] if personal or opts.compare else ["step"]
    if opts.against_glide:
        labels = ["glide", "worker" if opts.on_demand else primary]
    if opts.update_stall is not None:
        primary = "colors"
        labels = ["linear", "colors"] if personal else ["colors"]
    if opts.record_compare:
        labels.insert(0, "capture")
    label = "local" if personal else "compare" if opts.compare else labels[0]
    if (opts.compare or personal) and opts.raw:
        p.error("Comparisons already include a raw trial.")
    if opts.compare and seconds < 2:
        p.error("Use at least 2 seconds per comparison.")
    metal4 = opts.metal4 or (not opts.classic and "Renderer Metal4 1" in info)
    if opts.tile and not metal4:
        p.error("--tile needs a Metal 4 device.")
    if opts.reuse_first and not metal4:
        p.error("--reuse-first requires a Metal 4 device.")
    api = "Metal 4" if metal4 else "Classic Metal"
    if opts.smooth:
        if opts.update_stall is not None:
            api = f"{api} color updates at 10 Hz, {opts.update_stall} ms producer delay"
        elif opts.step_clock:
            api = f"Indexed {api} on the input-driven worker, one step per terminal submission"
        elif opts.against_glide:
            api = f"Glide and indexed {api}"
        elif opts.bands:
            api = f"Retained page with up to {opts.bands} compressed regions and edge timing"
        elif opts.tile:
            api = "Metal 4 direct operations (32 × 8)" + (
                " with original map control" if len(labels) > 1 else ""
            )
        elif opts.filter in ("finish", "taper"):
            api = f"Indexed {api}, {opts.filter} momentum finish"
        elif len(labels) > 1:
            api = f"Original classic, Glide and map {api}, retained Metal image"
        elif opts.surface:
            api = "Retained Metal image with edge timing"
    folder = Path(
        tempfile.mkdtemp(
            prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-") + label + "-", dir=out
        )
    )
    motion = folder / "motion.csv"
    if personal:
        import gesture
    if opts.replay:
        events = gesture.packets(opts.replay)
        motion.write_bytes(opts.replay.read_bytes())
        seconds = max(seconds, events[-1][0] * 1e-6 - 2)
    schedule = [labels]
    if opts.smooth and personal:
        import paired_replay

        schedule = paired_replay.schedule(labels, opts.rounds)
    env = dict(
        suite=source,
        schedule=schedule,
        displays=info,
        macos=sp.check_output(["sw_vers", "-productVersion"], text=True).strip(),
        executable=sha(exe),
        shaders=sha(ROOT / "build/scroll.metallib"),
    )
    if opts.step_clock:
        env["step_executable"] = sha(ROOT / "build/steps/scroll")
        env["step_shaders"] = sha(ROOT / "build/steps/scroll.metallib")
        if env["step_shaders"] != env["shaders"]:
            raise SystemExit(
                "The two workers use different shaders. Rebuild the experimental worker."
            )
    if opts.bands:
        env["bands_executable"] = sha(ROOT / "build/bands/scroll")
        env["bands_shaders"] = sha(ROOT / "build/bands/scroll.metallib")
        env["bands_limit"] = opts.bands
        env["contents_center"] = opts.center
    if opts.tile:
        env["tile_executable"] = sha(ROOT / "build/tile/scroll")
        env["tile_shaders"] = sha(ROOT / "build/tile/scroll.metallib")
        env["tile_labels"] = ["direct", "taper", "capture"]
    if (ROOT / "REVISION").is_file():
        env["revisions"] = (ROOT / "REVISION").read_text().splitlines()
    save(folder / "environment.json", env)
    print(f"{source.upper()}   {hz} Hz requested   {api}   {seconds:g} s per trial after warmup")
    print("Keep the lower-right window visible. Leave screen capture off.")
    if opts.on_demand:
        print(
            f"The worker path uses {opts.on_demand} drawables and assumes 120 Hz. A variable panel can change cadence."
        )
    if opts.compare or personal:
        for block, order in enumerate(schedule, 1):
            print(f"Launch order {block}    " + " → ".join(order))
    if opts.record_compare:
        print("Record once, then take your hands off the trackpad for the automatic replays.")
        print("Only this view’s relative timing, vertical positions and phases go into motion.csv.")
    if opts.inspect_input:
        print("Saving relative X/Y wheel deltas, phase, scroll count and timing inside this view only.")
        print(
            "After warmup, scroll slowly then moderately. Reverse without lifting, then catch a glide."
        )
        print("Also try several quick scrolls in one direction. Keep the pointer inside the view.")
    elif source == "wheel" or opts.record_compare:
        print(
            "After two seconds, flick over the list and lift your fingers. Let it settle before the next flick."
        )
    else:
        print("The program supplies the motion. No trackpad input is required.")
    print("Saving to", folder, flush=True)
    records = []
    launches = [(i, label) for i, order in enumerate(schedule, 1) for label in order]
    for iteration, label in launches:
        candidate = (not opts.floor and label != "raw") or label in ("floor", "capture", "worker")
        mode = "retained" if label == "raw" else opts.mode if candidate else "glide-linear"
        replay = personal and label != "capture"
        input_type = "replay" if replay else "wheel" if label == "capture" else source
        selected = (
            ("worker" if opts.on_demand else "surface" if opts.surface else primary)
            if opts.smooth and label == "capture"
            else label
        )
        if label == "capture" and opts.bands:
            selected = compressed
        if label == "capture" and opts.step_clock:
            selected = "step"
        worker = selected in ("worker", "step")
        edge = selected in ("surface", "page", "bands", "center")
        optimized = (
            edge
            or selected
            in (
                "map",
                "extended",
                "direct",
                "finish",
                "taper",
                "colors",
            )
            or (opts.smooth and worker)
        )
        if optimized:
            mode = "glide-map"
        use_four = metal4 and not edge and not (opts.smooth and selected == "raw")
        active_filter = "paced" if opts.smooth and selected == "glide" else opts.filter
        if selected in ("extended", "direct"):
            active_filter = "extend"
        if selected == "map" and opts.filter == "extend":
            active_filter = "settle"
        flags = [
            "--driver",
            "surface" if edge else "demand" if worker else "split",
            "--input",
            input_type,
            "--mode",
            mode,
            "--warmup",
            "2",
            "--seconds",
            str(seconds + 0.5 if replay else seconds),
            "--screen",
            str(opts.screen),
            "--hz",
            str(hz),
        ]
        if opts.bands:
            flags += ["--bands", "0" if selected == "page" else str(opts.bands)]
            if selected == "center":
                flags.append("--center")
        if worker:
            flags += ["--drawables", str(opts.on_demand), "--retry-final"]
            if opts.submit_on_worker:
                flags.append("--submit-on-worker")
        if opts.cards:
            flags.append("--cards")
            if opts.smooth:
                flags.extend(["--width", "1531", "--height", "961"])
        if opts.update_stall is not None:
            flags.extend(
                [
                    "--document",
                    "worker",
                    "--doc-hz",
                    "10",
                    "--stall",
                    str(opts.update_stall),
                    "--cadence",
                    "--confirm-first",
                ]
            )
        elif optimized:
            flags.append("--confirm-first")
            if not edge:
                flags.append("--cadence")
                if use_four:
                    flags.append("--reuse-first")
        if candidate:
            if opts.floor:
                flags.append("--confirm-first")
            if opts.retire_ms and (
                not opts.smooth or selected in ("map", "extended", "direct", "finish", "taper")
            ):
                flags += ["--retire-ms", str(opts.retire_ms)]
            if opts.reuse_first:
                flags.append("--reuse-first")
        if opts.inspect_input:
            flags += ["--wheel-fields", str(folder / "fields.csv")]
        if replay:
            flags += ["--replay-motion", str(motion)]
        if label == "capture":
            flags += ["--record-motion", str(motion)]
        if use_four:
            flags.append("--metal4")
        if label != "raw":
            flags += ["--filter", active_filter]
        print(
            f"Running {label}   {mode}   round {iteration}"
            + (f"   {active_filter}" if label != "raw" else ""),
            flush=True,
        )
        binary = (
            ROOT / "build/tile/scroll" if opts.tile and selected in ("direct", "taper") else exe
        )
        if selected == "step":
            binary = ROOT / "build/steps/scroll"
        if opts.bands:
            binary = ROOT / "build/bands/scroll"
        records.append(measured_trial(folder, binary, source, label, flags, opts.power, iteration))
        if opts.bands:
            actual = records[-1][0]
            if actual.get("cache_limit") != (0 if selected == "page" else opts.bands) or bool(
                actual.get("cache_center")
            ) != bool(selected == "center" and actual.get("cache_regions")):
                raise SystemExit("The page reported a different layout. Rebuild the retained page.")
        if opts.step_clock and bool(records[-1][0].get("step_clock")) != (selected == "step"):
            raise SystemExit("The worker reported the wrong final clock. Rebuild both workers.")
        if label == "capture":
            if not records[-1][0]["inputs"]:
                raise SystemExit(
                    "No scroll input received. Move the pointer over the test and flick after warmup."
                )
            print("Recording complete. The remaining windows replay it automatically.", flush=True)
    summaries = {x["label"]: x for x in analyze.process(folder)}
    lines = []
    trials = []
    for meta, zipped in records:
        tag = meta["label"].upper()
        if "--filter" in meta["args"]:
            tag += "    Momentum filter " + analyze.arg(meta["args"], "--filter", "")
        summary = summaries[meta["label"]]
        if opts.rounds > 1:
            tag += f"    Round {meta['iteration']}"
            with gzip.open(zipped, "rt") as f:
                trace = [{k: float(v) for k, v in t.items()} for t in csv.DictReader(f)]
            metrics, samples = analyze.analyze(meta, trace)
            summary = analyze.summarize([metrics], {meta["label"]: samples})[0]
        lines.append(tag)
        lines.append(report(summary, meta, zipped))
        if opts.inspect_input:
            import wheel_fields

            lines.append(wheel_fields.summarize(folder, meta, zipped))
        trials.append(folder / (meta["trial"] + ".json"))
    if opts.on_demand:
        lines.append(
            f"Worker requested {opts.on_demand} drawables. Read CPU submission separately from drawable acquisition. The response assumes a fixed 120 Hz display."
        )
    if opts.compare:
        from coast import evaluate

        legs = evaluate(folder)
        for label in labels:
            group = [r for r in legs if r["label"] == label]
            steps = [r["step_max_px"] for r in group if r["step_max_px"] is not None]
            settles = [r["stop_ms"] for r in group if r["stop_ms"] is not None]
            lines.append(
                f"{label.upper()}    Positive reports in slow tails {sum(r['positive'] for r in group)}    Zero reports {sum(r['zero'] for r in group)}"
            )
            lines.append(f"Exact stops {sum(r['at_destination'] for r in group)}/{len(group)}")
            if steps:
                lines.append(f"Largest visible tail step {max(steps):.3f} px")
            if settles:
                lines.append(f"Longest final packet to exact stop {max(settles):.1f} ms")
        lines.append(
            "The comparison uses local scripted AppKit events, with one launch per setting. Repeat for a stable comparison."
        )
    if personal:
        lines.extend(gesture.compare(folder, records, motion))
        if opts.smooth:
            lines[:0] = paired_replay.compare(folder, records, motion)
    if opts.bench and hz == 120:
        import continuous
        import wake

        events = gesture.packets(motion)
        windows, starts, turns = [], [], []
        for meta, zipped in records:
            with gzip.open(zipped, "rt") as f:
                rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
            strokes = continuous.sustained(meta, rows, events)
            launches = wake.judge(meta, rows, events, expected_starts=5)
            turn = continuous.turn(meta, rows, events)
            windows.extend(strokes)
            starts.extend(launches)
            turns.append(turn)
            times = [v["move_ms"] for v in launches if v["success"]]
            lines.append(
                f"{meta['trial'].upper()}    Clean fixed 120 Hz contact windows {sum(x['clean'] for x in strokes)}/{len(strokes)}    Shortfall {sum(x['shortfall'] for x in strokes)}    Step errors over 1 px {sum(x['bad_step'] for x in strokes)}"
            )
            turn_ms = f"{turn['turn_ms']:.1f} ms" if turn["observed"] else "unconfirmed"
            delay = f"{max(times):.1f} ms" if times else "unconfirmed"
            lines.append(
                f"Starts observed {len(times)}/{len(launches)}    Slowest {delay}    Reversal {turn_ms}"
            )
        lines.append(
            "These contact scores assume fixed 120 Hz. A variable refresh panel can change cadence."
        )
        for name, data in [("contact", windows), ("starts", starts), ("turns", turns)]:
            analyze.write_table(folder / (name + ".csv"), data)
    if any(m.get("edge_width") for m, _ in records):
        lines.append(
            "Cached pages report the one-pixel-wide Metal edge. Redrawn paths report whole-drawable timings."
        )
    text = "\n".join(lines) + "\n"
    (folder / "Report.txt").write_text(text)
    print("\n" + text)
    print("Saved", folder / "Report.txt")
    if any(m["callbacks"] for m, _ in records):
        import view

        view.build([p for p, (m, _) in zip(trials, records) if m["callbacks"]], folder / "Trace.html")
        print("Inspect frames in", folder / "Trace.html")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Benchmark stopped.")
