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
