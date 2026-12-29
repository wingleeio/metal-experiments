"""Exercise the local replay launcher with published GPU output in place of new windows."""

from pathlib import Path
import sys
import unittest
import json
import gzip
from unittest.mock import patch
from tempfile import TemporaryDirectory
import contextlib
import io
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
import manual
import view


class LauncherTests(unittest.TestCase):
    def test_launch_lock_lifetime(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with manual.trial_lock(folder):
                with self.assertRaises(SystemExit):
                    with manual.trial_lock(folder):
                        self.fail("Second launch succeeded")
            with manual.trial_lock(folder):
                self.assertTrue((folder / ".lock").exists())

    def test_drawable_wait_is_not_a_deadline(self):
        sample = view.read_trial(ROOT / "lab/data/source/demandTwo0-01.json")
        self.assertTrue(sample["worker"])
        self.assertTrue(any(row["fetch"] and row["fetch"] > 1 for row in sample["frames"]))
        self.assertTrue(all(row["margin"] is None for row in sample["frames"]))
        self.assertEqual(
            sum(r["presented_ms"] is not None for r in sample["frames"]), sample["positive"]
        )

    def test_portable_floor_bench_scores_named_copy(self):
        # The saved trial uses motion.csv on every machine. The file name
        # cannot tell the four- and five-start fixtures apart.
        import csv

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build").mkdir()
            (root / "REVISION").write_text("kit\\n")
            for exe in ["scroll", "display", "scroll.metallib"]:
                (root / "build" / exe).touch()
            fixtures = root / "lab/fixtures"
            fixtures.mkdir(parents=True)
            (fixtures / "continuous.csv").write_bytes(
                (ROOT / "lab/fixtures/continuous.csv").read_bytes()
            )

            def display(args, **unused):
                if args[0] == "sw_vers":
                    return "26.4\\n"
                return "Panel maxHz 120 modeHz 120 asleep 0 size pts 1600 x 900\\nRenderer Metal4 1\\n"

            def launch(args, **unused):
                self.assertIn("--replay-motion", args)
                self.assertEqual(Path(args[args.index("--replay-motion") + 1]).name, "motion.csv")
                variant = args[args.index("--mode") + 1]
                if "--submit-on-worker" in args:
                    case = "api1/map4-01"
                elif variant == "glide-linear":
                    case = "hold1/original-01"
                else:
                    case = "index1/opaque-01"
                original = ROOT / "floor/data" / case
                Path(args[2]).write_bytes(gzip.decompress(original.with_suffix(".csv.gz").read_bytes()))
                return subprocess.CompletedProcess(
                    args, 0, stdout=original.with_suffix(".json").read_text(), stderr=""
                )

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", launch),
                patch.object(
                    sys,
                    "argv",
                    [
                        "manual.py",
                        "--floor",
                        "--bench",
                        "--mode",
                        "glide-map",
                        "--metal4",
                        "--on-demand",
                        "2",
                        "--submit-on-worker",
                    ],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            (folder,) = [d for d in (root / "results").iterdir() if d.is_dir()]
            for name, n in [("starts", 15), ("contact", 12), ("turns", 3)]:
                with (folder / (name + ".csv")).open() as f:
                    self.assertEqual(len(list(csv.DictReader(f))), n)
            self.assertTrue((folder / "Trace.html").is_file())
            self.assertIn("Starts observed", (folder / "Report.txt").read_text())

    def test_capture_and_worker_replay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build").mkdir()
            (root / "REVISION").write_text("test\n")
            for exe in ["scroll", "display", "scroll.metallib"]:
                (root / "build" / exe).touch()
            fixture = (ROOT / "lab/fixtures/mixed.csv").read_bytes()
            scripts = []

            def display(args, **unused):
                if args[0] == "sw_vers":
                    return "26.4\n"
                return "Test scale 2.0 maxHz 120 modeHz 120 asleep 0 size pts 3200 x 1800\nRenderer Metal4 1\n"

            def host(args, **unused):
                self.assertEqual(args[1], "--csv")
                dest = Path(args[2])
                mode = args[args.index("--mode") + 1]
                driver = args[args.index("--driver") + 1]
                if "--record-motion" in args:
                    motion = Path(args[args.index("--record-motion") + 1])
                    self.assertEqual(args[args.index("--input") + 1], "wheel")
                    self.assertFalse(motion.exists())
                    motion.write_bytes(fixture)
                else:
                    self.assertEqual(args[args.index("--input") + 1], "replay")
                    self.assertEqual(
                        Path(args[args.index("--replay-motion") + 1]).read_bytes(), fixture
                    )
                log = "mixed/raw-01" if mode == "retained" else "mixed/linear-01"
                if driver == "demand":
                    self.assertEqual(args[args.index("--drawables") + 1], "2")
                    self.assertIn("--retry-final", args)
                    self.assertEqual(mode, "glide-linear")
                    log = "source/demandTwo0-01"
                scripts.append((mode, driver))
                source = ROOT / "lab/data" / log
                dest.write_bytes(gzip.decompress(source.with_suffix(".csv.gz").read_bytes()))
                return subprocess.CompletedProcess(
                    args, 0, stdout=source.with_suffix(".json").read_text(), stderr=""
                )

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", host),
                patch.object(sys, "argv", ["manual.py", "--record-compare", "--on-demand"]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(
                scripts,
                [
                    ("glide-linear", "split"),
                    ("retained", "split"),
                    ("glide-linear", "split"),
                    ("glide-linear", "demand"),
                ],
            )
            folder = next(p for p in (root / "results").iterdir() if p.is_dir())
            self.assertEqual((folder / "motion.csv").read_bytes(), fixture)
            self.assertEqual((folder / "Report.txt").read_text().count("Exact stops 4/4"), 3)
            self.assertIn("Worker drawable acquisition P99", (folder / "Report.txt").read_text())
            self.assertGreater((folder / "Trace.html").stat().st_size, 10000)
            for name in ["raw", "glide", "worker"]:
                meta = json.loads((folder / (name + "-01.json")).read_text())
                self.assertEqual(meta["motion_sha256"], manual.sha(folder / "motion.csv"))
                self.assertNotIn(str(root), str(meta["args"]))

    def test_smooth_kit_uses_tested_drivers(self):
        import csv

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build").mkdir()
            (root / "REVISION").write_text("kit\n")
            for name in ("scroll", "display", "scroll.metallib"):
                (root / "build" / name).touch()
            fixtures = root / "lab/fixtures"
            fixtures.mkdir(parents=True)
            (fixtures / "continuous.csv").write_bytes(
                (ROOT / "lab/fixtures/continuous.csv").read_bytes()
            )
            cases = []

            def display(args, **unused):
                if args[0] == "sw_vers":
                    return "26.4\n"
                return "Panel maxHz 120 modeHz 120 asleep 0 size pts 1600 x 900\nRenderer Metal4 1\n"

            def launch(args, **unused):
                mode = args[args.index("--mode") + 1]
                driver = args[args.index("--driver") + 1]
                case = {"retained": "original", "glide-linear": "glide", "glide-map": "map"}[mode]
                if driver == "surface":
                    self.assertEqual(mode, "glide-map")
                    case = "surface"
                elif case == "map" and "extend" in args:
                    case = "extended"
                cases.append(case)
                self.assertEqual("--metal4" in args, case in ("glide", "map", "extended"))
                self.assertEqual("--confirm-first" in args, case in ("surface", "map", "extended"))
                self.assertEqual("--cadence" in args, case in ("map", "extended"))
                self.assertEqual("--reuse-first" in args, case in ("map", "extended"))
                self.assertEqual("--filter" in args, case != "original")
                if case != "original":
                    self.assertEqual(
                        args[args.index("--filter") + 1],
                        "paced" if case == "glide" else "settle" if case == "map" else "extend",
                    )
                self.assertEqual(args[args.index("--width") + 1], "1531")
                self.assertEqual(args[args.index("--height") + 1], "961")
                self.assertEqual(args[args.index("--seconds") + 1], "13.0")
                source = (
                    ROOT
                    / (
                        "surface/stop/data/contact1"
                        if case in ("extended", "surface")
                        else "surface/data/contact1"
                    )
                    / (case + "-01")
                )
                Path(args[2]).write_bytes(gzip.decompress(source.with_suffix(".csv.gz").read_bytes()))
                return subprocess.CompletedProcess(
                    args, 0, stdout=source.with_suffix(".json").read_text(), stderr=""
                )

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", launch),
                patch.object(sys, "argv", ["manual.py", "--smooth", "--bench", "--cards"]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(cases, ["original", "glide", "map", "extended", "surface"])
            (folder,) = [d for d in (root / "results").iterdir() if d.is_dir()]
            for name, n in [("starts", 25), ("contact", 20), ("turns", 5)]:
                with (folder / (name + ".csv")).open() as stream:
                    self.assertEqual(len(list(csv.DictReader(stream))), n)
            report = (folder / "Report.txt").read_text()
            self.assertEqual(report.count("Exact stops 4/4"), 5)
            self.assertEqual(report.count("Compositor GPU time unmeasured"), 1)
            self.assertEqual(report.count("GPU work P99"), 4)
            self.assertTrue((folder / "Trace.html").is_file())
            edge = view.read_trial(folder / "surface-01.json")
            self.assertTrue(all(r.get("gpu") is None for r in edge["frames"]))

            with (folder / "replays.csv").open() as f:
                comparisons = list(csv.DictReader(f))
                self.assertEqual(len(comparisons), 5)
                self.assertEqual(comparisons[-1]["feedback"], "edge")
                self.assertEqual(comparisons[-1]["gpu_ms"], "")
                self.assertTrue(all(not r["gpu_mw"] for r in comparisons))
            with (folder / "vs-glide.csv").open() as f:
                self.assertEqual({r["label"] for r in csv.DictReader(f)}, {"raw", "map", "extended"})

            cases.clear()
            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", launch),
                patch.object(
                    sys,
                    "argv",
                    ["manual.py", "--smooth", "--bench", "--cards", "--rounds", "2", "--against-glide"],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(cases, ["glide", "extended", "extended", "glide"])
            (paired,) = [d for d in (root / "results").iterdir() if d.is_dir() and d != folder]
            with (paired / "vs-glide.csv").open() as f:
                comparison = {r["metric"]: r for r in csv.DictReader(f)}
                self.assertEqual(comparison["gpu_ms"]["pairs"], "2")
                self.assertEqual(comparison["gpu_ms"]["lower"], "2")
                self.assertEqual(comparison["end_mib"]["lower"], "2")
                self.assertLess(float(comparison["gap_ms"]["median_change_pct"]), -70)
                self.assertNotIn("gpu_mw", comparison)
            self.assertTrue((paired / "glide-02.json").exists())
            self.assertIn("Round 2", (paired / "Report.txt").read_text())

            # Reuse the old driver traces strictly as a launcher fixture.
            # The new positions are independently validated by replay.c.
            for variant in ("finish", "taper"):
                prior = set((root / "results").glob("*/vs-extended.csv"))
                requested = []

                def finish_launch(args, **kw):
                    opts = list(args)
                    i = opts.index("--filter") + 1
                    requested.append(opts[i])
                    self.assertIn(opts[i], ("extend", variant))
                    opts[i] = "extend"
                    return launch(opts, **kw)

                with (
                    patch.object(manual, "ROOT", root),
                    patch.object(manual.sp, "check_output", display),
                    patch.object(manual.sp, "run", finish_launch),
                    patch.object(
                        sys,
                        "argv",
                        [
                            "manual.py",
                            "--smooth",
                            "--bench",
                            "--cards",
                            "--rounds",
                            "2",
                            "--filter",
                            variant,
                        ],
                    ),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    manual.main()
                self.assertEqual(requested, ["extend", variant, variant, "extend"])
                (summary,) = list(set((root / "results").glob("*/vs-extended.csv")) - prior)
                with summary.open() as stream:
                    records = list(csv.DictReader(stream))
                    self.assertTrue(records)
                    self.assertTrue(
                        all(
                            r["reference"] == "extended" and r["label"] == variant and r["pairs"] == "2"
                            for r in records
                        )
                    )

            build = root / "build"
            (build / "tile").mkdir()
            for f in ("scroll", "scroll.metallib"):
                (build / "tile" / f).write_bytes(b"other")
            ordered = []

            def tiled(args, **kw):
                opts = list(args)
                idx = opts.index("--filter") + 1
                ordered.append((Path(opts[0]).parent.name, opts[idx]))
                opts[idx] = "extend"
                return launch(opts, **kw)

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", tiled),
                patch.object(
                    sys,
                    "argv",
                    ["manual.py", "--smooth", "--bench", "--tile", "--cards", "--filter", "taper"],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(ordered, [("build", "extend"), ("tile", "extend"), ("tile", "taper")])
            sessions = [
                json.loads(f.read_text()) for f in (root / "results").glob("*/environment.json")
            ]
            (meta,) = [s for s in sessions if "tile_executable" in s]
            self.assertNotEqual(meta["executable"], meta["tile_executable"])
            self.assertNotEqual(meta["shaders"], meta["tile_shaders"])

            # Exercise every new selection with the archived surface trace
            # as a launcher fixture. No display probe or scroll app is run.
            alt = build / "bands"
            alt.mkdir()
            for name in ("scroll", "scroll.metallib"):
                (alt / name).write_bytes(b"reduced")
            limits = []

            def page_launch(args, **kw):
                self.assertEqual(Path(args[0]).parent, alt)
                self.assertEqual(args[args.index("--driver") + 1], "surface")
                self.assertEqual(args[args.index("--filter") + 1], "taper")
                limit = int(args[args.index("--bands") + 1])
                limits.append(limit)
                flags = list(args)
                flags[flags.index("--filter") + 1] = "extend"
                response = launch(flags, **kw)
                meta = json.loads(response.stdout)
                meta.update(
                    cache_columns=907 if limit else 1531,
                    cache_regions=limit,
                    cache_limit=limit,
                    cache_center="--center" in args,
                )
                response.stdout = json.dumps(meta)
                return response

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", page_launch),
                patch.object(
                    sys,
                    "argv",
                    [
                        "manual.py",
                        "--smooth",
                        "--bench",
                        "--cards",
                        "--bands",
                        "4",
                        "--rounds",
                        "2",
                    ],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(limits, [0, 4, 4, 0])
            (path,) = list((root / "results").glob("*/vs-page.csv"))
            with path.open() as f:
                matches = {r["metric"]: r for r in csv.DictReader(f)}
            self.assertEqual(matches["cpu_ms"]["pairs"], "2")
            self.assertNotIn("gpu_ms", matches)
            self.assertIn("Stored columns 907 of 1531", (path.parent / "Report.txt").read_text())
            config = json.loads((path.parent / "environment.json").read_text())
            self.assertEqual(config["bands_limit"], 4)
            self.assertNotEqual(config["bands_executable"], config["executable"])

            self.assertEqual(matches["stop_ms"]["pairs"], "2")

            def center_launch(args, **kw):
                self.assertEqual("--center" in args, args[args.index("--bands") + 1] == "4")
                return page_launch(args, **kw)

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", center_launch),
                patch.object(
                    sys,
                    "argv",
                    ["manual.py", "--smooth", "--bench", "--cards", "--bands", "4", "--center"],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(limits, [0, 4, 4, 0, 0, 4])
            (ci,) = list((root / "results").glob("*/center-01.json"))
            self.assertTrue(json.loads(ci.read_text())["cache_center"])
            self.assertIn("stop_ms", (ci.parent / "vs-page.csv").read_text())

            alt = build / "steps"
            alt.mkdir()
            (alt / "scroll").write_bytes(b"step")
            (alt / "scroll.metallib").write_bytes((build / "scroll.metallib").read_bytes())
            clocks = []

            def step_launch(args, **kw):
                clock = Path(args[0]).parent == alt
                clocks.append(clock)
                self.assertIn("--retry-final", args)
                self.assertIn("--submit-on-worker", args)
                self.assertEqual(args[args.index("--drawables") + 1], "2")
                self.assertEqual(args[args.index("--driver") + 1], "demand")
                self.assertEqual(args[args.index("--filter") + 1], "extend")
                source = ROOT / "surface/stop/data/contact1/worker-01"
                Path(args[2]).write_bytes(
                    gzip.decompress(source.with_suffix(".csv.gz").read_bytes())
                )
                meta = json.loads(source.with_suffix(".json").read_text())
                meta["step_clock"] = clock
                return subprocess.CompletedProcess(args, 0, stdout=json.dumps(meta), stderr="")

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", step_launch),
                patch.object(
                    sys,
                    "argv",
                    [
                        "manual.py",
                        "--smooth",
                        "--bench",
                        "--cards",
                        "--on-demand",
                        "2",
                        "--step-clock",
                        "--rounds",
                        "2",
                    ],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            self.assertEqual(clocks, [False, True, True, False])
            (out,) = list((root / "results").glob("*/vs-worker.csv"))
            with out.open() as f:
                steps = {r["metric"]: r for r in csv.DictReader(f)}
            for metric in ("stop_ms", "step_px", "cpu_ms", "gpu_ms"):
                self.assertEqual(steps[metric]["pairs"], "2")

    def test_incompatible_clock_or_center(self):
        for opts in (
            ["--center"],
            ["--step-clock"],
            ["--on-demand", "--step-clock", "--filter", "settle"],
            ["--step-clock", "--on-demand", "--against-glide"],
        ):
            with (
                patch.object(sys, "argv", ["manual.py", "--smooth", *opts]),
                patch.object(manual.sp, "run", side_effect=AssertionError("unexpected subprocess")),
                patch.object(
                    manual.sp, "check_output", side_effect=AssertionError("unexpected subprocess")
                ),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as raised,
            ):
                manual.main()
            self.assertEqual(raised.exception.code, 2)

    def test_incompatible_band_options(self):
        for opts in (
            ["--tile"],
            ["--update-stall", "10"],
            ["--on-demand"],
            ["--filter", "finish"],
            ["--metal4"],
        ):
            with (
                patch.object(sys, "argv", ["manual.py", "--smooth", "--bands", "2", *opts]),
                patch.object(manual.sp, "run", side_effect=AssertionError("unexpected subprocess")),
                patch.object(
                    manual.sp, "check_output", side_effect=AssertionError("unexpected subprocess")
                ),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as raised,
            ):
                manual.main()
            self.assertEqual(raised.exception.code, 2)

    def test_finish_requires_full_drawable_driver(self):
        for opts in (["--surface"], ["--on-demand"], ["--smooth", "--on-demand"]):
            with (
                patch.object(sys, "argv", ["manual.py", "--filter", "finish", *opts]),
                patch.object(manual.sp, "run", side_effect=AssertionError("unexpected subprocess")),
                patch.object(
                    manual.sp, "check_output", side_effect=AssertionError("unexpected subprocess")
                ),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as raised,
            ):
                manual.main()
            self.assertEqual(raised.exception.code, 2)

    def test_capture_only_happens_once(self):
        import paired_replay

        self.assertEqual(
            paired_replay.schedule(["capture", "glide", "extended"], 4),
            [
                ["capture", "glide", "extended"],
                ["extended", "glide"],
                ["glide", "extended"],
                ["extended", "glide"],
            ],
        )

    def test_color_update_comparison_separates_motion_from_repaint(self):
        import csv

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "build").mkdir()
            for name in ("scroll", "scroll.metallib", "display"):
                (root / "build" / name).touch()
            motion = ROOT / "lab/fixtures/continuous.csv"

            def display(args, **unused):
                if args[0] == "sw_vers":
                    return "26.4\n"
                return "Panel maxHz 120 modeHz 120 asleep 0 size pts 1600 x 900\nRenderer Metal4 1\n"

            def launch(args, **unused):
                self.assertEqual(args[args.index("--document") + 1], "worker")
                self.assertEqual(args[args.index("--doc-hz") + 1], "10")
                self.assertEqual(args[args.index("--stall") + 1], "50")
                self.assertEqual(args[args.index("--filter") + 1], "extend")
                self.assertIn("--cadence", args)
                self.assertIn("--confirm-first", args)
                self.assertNotIn("--reuse-first", args)
                name = {"glide-linear": "linear50", "glide-map": "colors50"}[
                    args[args.index("--mode") + 1]
                ]
                src = ROOT / "surface/paint/data/contact0" / (name + "-01")
                Path(args[2]).write_bytes(gzip.decompress(src.with_suffix(".csv.gz").read_bytes()))
                return subprocess.CompletedProcess(
                    args, 0, stdout=src.with_suffix(".json").read_text(), stderr=""
                )

            with (
                patch.object(manual, "ROOT", root),
                patch.object(manual.sp, "check_output", display),
                patch.object(manual.sp, "run", launch),
                patch.object(
                    sys,
                    "argv",
                    ["manual.py", "--smooth", "--replay", str(motion), "--update-stall", "50"],
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                manual.main()
            (folder,) = [d for d in (root / "build/gestures").iterdir() if d.is_dir()]
            with (folder / "replays.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([r["label"] for r in rows], ["linear", "colors"])
            for t in rows:
                self.assertEqual(t["exact"], "4")
                self.assertLess(float(t["gap_ms"]), float(t["report_gap_ms"]))
            self.assertTrue((folder / "vs-linear.csv").exists())
            self.assertIn("Document revisions", (folder / "Report.txt").read_text())
            self.assertFalse((folder / "vs-glide.csv").exists())
