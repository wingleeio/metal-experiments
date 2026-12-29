"""App updates must not affect the real compositor workload or the image gate."""

import copy
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from surface.coast import check, audit, cost


class Keyframes(unittest.TestCase):
    def test_counts_and_balance(self):
        counts = {"list": 792, "cards": 727, "wide": 704}
        for scene, total in counts.items():
            data, expected = cost.stream(scene)
            self.assertEqual(total, len(expected))
            self.assertEqual(expected[-1][1] + 1, len(data.splitlines()))
            order = [key for _, s, key in cost.plan() if s == scene]
            self.assertEqual(len(order), 16)
            self.assertEqual(order[::2].count("M"), 4)
            self.assertTrue(all(a != b for a, b in zip(order[::2], order[1::2])))

    def test_gate_rejects_an_inexact_stop(self):
        rows = []
        for kind in "MKI":
            rows.append(
                dict(
                    mode=kind,
                    images=3,
                    cases=1,
                    same_as_manual=3,
                    reversals=0,
                    repeats=0,
                    bad_integer=0,
                    over_one=0,
                    over_004=0,
                    max_end_px=0,
                )
            )
        audit.gate(rows)
        for key in (
            "reversals",
            "repeats",
            "over_004",
            "bad_integer",
            "over_one",
            "max_end_px",
            "same_as_manual",
        ):
            bad = copy.deepcopy(rows)
            bad[1][key] = 1
            with self.assertRaises(AssertionError):
                audit.gate(bad)

    def test_interruption_and_model_endpoint(self):
        points = list(check.rows_for(1, (3071.75, 3072.0, 3072.25)))
        self.assertEqual(
            [p[2] for p in points if p[0] == "K"],
            [3071.75, 3071.875, 3072.0, 3072.125, 3072.25, 3072.25, 3072.25],
        )
        self.assertEqual(points[-2:], [("I", 1, 377.0), ("I", 6, 377.0)])
