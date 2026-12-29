"""Regression checks against hardware traces without starting a desktop."""

import csv
import gzip
import json
from pathlib import Path
import unittest

from surface import report
from surface.cache import report as cost

ROOT = Path(__file__).resolve().parents[1]


def example(directory, trial):
    folder = ROOT / "surface" / directory
    meta = json.loads((folder / (trial + ".json")).read_text())
    with gzip.open(folder / (trial + ".csv.gz"), "rt") as trace:
        frames = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(trace)]
    return meta, frames, report.meter(folder)


class Results(unittest.TestCase):
    def test_charge_unsuccessful_work(self):
        m, frames, samples = example("data/contact1", "map-01")
        row, _, _, _ = report.one(m, frames, samples)
        self.assertGreater(row["zero"], 0)
        self.assertGreater(row["gpu_us_each"], row["gpu_us_submit"])
        self.assertAlmostEqual(row["gpu_ms"] * 1000, row["gpu_us_each"] * row["positive"])
        self.assertAlmostEqual(row["gpu_mj"] * 1000, row["gpu_uj_each"] * row["positive"])
        self.assertAlmostEqual(row["cpu_ms"] * 1000, row["cpu_us_each"] * row["positive"])

    def test_edge_is_separate_from_full_drawable(self):
        m, frames, samples = example("data/contact1", "surface-01")
        row, stops, moves, windows = report.one(m, frames, samples)
        self.assertEqual(row["feedback"], "edge")
        self.assertGreater(row["cache_gpu_us"], 0)
        self.assertGreater(row["gpu_mw"], 0)
        for k in ("gpu_us_each", "gpu_us_submit", "gpu_ms", "gpu_us_p99"):
            self.assertIsNone(row[k])
        self.assertEqual((len(stops), len(moves), len(windows)), (4, 5, 4))

    def test_missing_frames_still_count_with_no_zero_reports(self):
        m, frames, samples = example("wake/data/clock0", "target-01")
        row, *_ = report.one(m, frames, samples)
        self.assertEqual(row["zero"], 0)
        self.assertGreater(row["skipped"], 0)
        self.assertGreater(row["clock_gaps"], 0)
        self.assertIsNone(row["late_return"])

    def test_meter_gap_cannot_be_scored_as_a_power_win(self):
        m, frames, samples = example("data/contact1", "glide-01")
        with self.assertRaises(ValueError):
            report.one(m, frames, samples[::2])

    def test_cache_requires_equal_work(self):
        summary = cost.reconstruct(ROOT / "surface/cache/data/m4/list")["summary.csv"]
        self.assertEqual(len(summary), 7)
        self.assertEqual({t["passes"] for t in summary if t["label"] != "idle"}, {51200})
        idle = next(r for r in summary if r["label"] == "idle")
        self.assertIsNone(idle["gpu_uj"])
        self.assertGreater(idle["gpu_mw"], 0)

    def test_active_slot_only_after_preparation(self):
        from surface.paint import stalls

        meta, frames, _ = example("paint/data/clock", "colors50-02")
        results = stalls.score(meta, frames)
        self.assertTrue(all(row["distinct"] >= 2 for row in results))
        first = next(t for t in frames if t["commit"] and t["generation"] > 0)
        generation = int(first["generation"])
        first["sampled"] = meta["producer_times"][generation - 1][3] - 0.00001
        with self.assertRaises(AssertionError):
            stalls.score(meta, frames)

    def test_paired_work(self):
        from surface.paint import contact

        info = report.reconstruct(ROOT / "surface/paint/data/clock")
        changes = contact.comparisons(info["trials.csv"])
        data = {r["metric"]: r for r in changes if r["delay"] == "all"}
        self.assertEqual(data["gpu_ms"]["lower"], 9)
        self.assertEqual(data["phys_mib"]["pairs"], 10)
        self.assertIsNone(data["clock_gaps"]["median_change_pct"])

    def test_interruption_is_not_a_zero_or_a_matched_run(self):
        from surface.paint import contact

        folder = ROOT / "surface/paint/data/contact1"
        with self.assertRaises(FileNotFoundError) as missing:
            report.reconstruct(folder)
        self.assertEqual(Path(missing.exception.filename).name, "colors50-03.json")
        result = contact.reconstruct(folder)
        completed = result["trials.csv"]
        self.assertEqual(len(completed), 9)
        self.assertEqual(completed[-1]["trial"], "linear50-03")
        matched = {r["trial"] for r in completed[:-1]}
        for name in ("moving.csv", "stalls.csv"):
            self.assertEqual({r["trial"] for r in result[name]}, matched)
        self.assertEqual({r["runs"] for r in result["summary.csv"]}, {2})
        totals = [r["pairs"] for r in result["change.csv"] if r["delay"] == "all"]
        self.assertEqual(set(totals), {4})
        self.assertEqual(sum(r["endpoints"] for r in result["coasts.csv"]), 32)

    def test_recorded_comparison_covers_entire_replays(self):
        from lab import recorded

        rows = recorded.reconstruct()["results.csv"]
        self.assertEqual([r["path"] for r in rows], recorded.LABELS)
        for row in rows:
            self.assertEqual(row["reported"], row["positive"] + row["zero"])
            self.assertEqual(row["exact"], 4)
            self.assertGreater(row["coverage"], 0.97)
        original, _, _, smooth, edge = rows
        self.assertEqual((original["changed_images"], smooth["changed_images"]), (8, 142))
        self.assertLess(smooth["image_gap_ms"], original["image_gap_ms"])
        self.assertLess(smooth["gpu_ms"], original["gpu_ms"])
        self.assertGreater(smooth["gpu_mw"], original["gpu_mw"])
        self.assertGreater(smooth["cpu_ms"], original["cpu_ms"])
        self.assertGreater(smooth["stop_ms"], original["stop_ms"])
        self.assertIsNone(edge["image_gap_ms"])
        self.assertIsNone(edge["gpu_ms"])

    def test_launcher_defaults_to_offline_review(self):
        import shutil
        import subprocess
        import tempfile

        # Give the entry point only an offline review stub, never a renderer.
        with tempfile.TemporaryDirectory() as working:
            folder = Path(working)
            launcher = folder / "Smooth.command"
            shutil.copy(ROOT / launcher.name, launcher)
            review = folder / "Review.command"
            review.write_text('#!/bin/sh\necho "offline $*"\n')
            review.chmod(0o700)
            for args in ([], ["--html", "example.html"]):
                result = subprocess.run([launcher, *args], capture_output=True, check=True, text=True)
                self.assertEqual(result.stdout, "offline " + " ".join(args) + "\n")
            blocked = subprocess.run([launcher, "--bench"], capture_output=True, text=True)
            self.assertEqual(blocked.returncode, 2)
            self.assertIn("WindowServer", blocked.stderr)
