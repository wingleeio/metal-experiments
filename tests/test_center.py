"""Audit time accounting and pairing without launching the compositor."""

import itertools
import unittest
from surface.center import report, run


class ClockAudit(unittest.TestCase):
    def test_union_of_command_intervals(self):
        self.assertEqual(report.union([]), 0)
        # Out of order, nested, overlapping, contiguous and disjoint.
        self.assertEqual(
            report.union([(91, 97), (4, 21), (6, 8), (0, 5), (20, 26), (80, 90), (90, 91)]), 43
        )
        self.assertEqual(report.union([(0, 1), (0, 1), (3, 4)]), 2)
        for a, b in ((0, 0), (5, 4), (0, float("inf")), (float("nan"), 2)):
            with self.assertRaises(AssertionError):
                report.union([(a, b)])

    def test_each_arm_twice_at_each_ordinal(self):
        orders = list(run.schedule())
        self.assertEqual(len(orders), 72)
        for k in run.ARMS:
            self.assertEqual(
                sorted(index % 6 for index, (_, arm, _) in enumerate(orders) if arm == k),
                sorted(list(range(6)) * 2),
            )
        for x, y in itertools.combinations(run.ARMS, 2):
            pairs = [
                [arm for block, arm, phase in orders if b == block and arm in (x, y)]
                for b in range(1, 13)
            ]
            self.assertEqual(pairs.count([x, y]), 6)
            self.assertEqual(pairs.count([y, x]), 6)

    def test_matched_deltas_and_incomplete_schedules(self):
        rows = [
            dict({k: 3.0 + ord(a) - ord("A") for k in report.METRICS}, index=i, block=b, arm=a, phase=p)
            for i, (b, a, p) in enumerate(run.schedule(), 1)
        ]
        changes = report.tables(rows)["changes.csv"]
        self.assertEqual(len(changes), 15 * len(report.METRICS))
        self.assertTrue(all(r["higher"] == 12 and not r["lower"] for r in changes))
        self.assertAlmostEqual(changes[0]["paired_pct"], 100 / 3)
        for bad in (rows[:-1], rows + rows[:1], [rows[1], rows[0]] + rows[2:]):
            with self.assertRaises(AssertionError):
                report.tables(bad)
