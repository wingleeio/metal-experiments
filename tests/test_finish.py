"""Pin both schedules and check the same set of stop opportunities."""

import csv
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surface.finish import cost, report


class FinishTests(unittest.TestCase):
    def test_orders_and_input_counts(self):
        plan = list(cost.plan())
        self.assertEqual(len(set(plan)), 32)
        for work in cost.WORK:
            for scene in cost.SCENES:
                order = [t[-1] for t in plan if t[1:3] == (work, scene)]
                self.assertEqual(order[0::2].count("finish"), 2)
                self.assertTrue(all(a != b for a, b in zip(order[0::2], order[1::2])))
        actual = {k: len(t[1]) for k, t in cost.inputs().items()}
        for scene, base in (("cards", 1093), ("list", 1083)):
            self.assertEqual(actual["whole", scene, "extended"], base)
            self.assertEqual(actual["whole", scene, "finish"], base - 4)
            self.assertEqual(actual["ends", scene, "extended"], 6 * 128)
            self.assertEqual(actual["ends", scene, "finish"], 5 * 128)

    def test_displacement_after_a_lost_refresh(self):
        pts = [(1.0, 0), (1.0 + 1 / 120, 1), (1.0 + 3 / 120, 2), (1.0 + 4 / 120, 2)]
        delta = report.changes(pts, {0: 3071.625, 1: 0.0, 2: 0.125})
        self.assertAlmostEqual(delta["peak_delta_px"], 0.375)
        self.assertAlmostEqual(delta["last_step_px"], 0.125)

    def test_reference_matches_and_endpoints(self):
        with (report.DATA / "trials.csv").open() as f:
            checks = list(csv.DictReader(f))
        self.assertEqual(sum(int(r["total"]) for r in checks), 87203)
        self.assertTrue(
            all(int(r["changed"]) == int(r["pending"]) == int(r["worst"]) == 0 for r in checks)
        )
        with (report.DATA / "stops.csv").open() as f:
            rows = list(csv.DictReader(f))

        def lookup(path):
            return {(r["trial"], r["leg"]): r for r in rows if r["path"] == path}

        ref = lookup("extended")
        candidate = lookup("finish")
        self.assertEqual(len(candidate), 312)
        self.assertEqual(ref.keys(), candidate.keys())
        self.assertEqual(sum(int(r["first_exact_zero"]) for r in candidate.values()), 1)
        for k, f in candidate.items():
            self.assertEqual(int(f["resolved"]), 1)
            self.assertEqual(int(f["backwards"]), 0)
            for field in ("exact_ms", "half_ms", "attempts", "max_change_interval_ms"):
                self.assertLessEqual(float(f[field]), float(ref[k][field]))
