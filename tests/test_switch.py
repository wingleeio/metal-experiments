import unittest
from itertools import permutations
from surface.switch import run, report


class ClosePower(unittest.TestCase):
    def test_each_piece_balanced_across_repeats(self):
        order = run.order()
        self.assertEqual(order, run.order())
        self.assertEqual(len(order), 512)
        for i in range(run.PIECES):
            rows = order[i :: run.PIECES]
            for a, b in permutations("ISBF", 2):
                self.assertEqual(sum(a + b in r for r in rows), 2)
                self.assertEqual(sum(r.index(a) < r.index(b) for r in rows), 4)

    def test_require_both_orders_and_full_energy(self):
        rows = []
        for i, sequence in enumerate(run.order()):
            for arm in sequence:
                rows.append(
                    dict(
                        index=len(rows),
                        round=i // 64 + 1,
                        piece=i % 64,
                        arm=arm,
                        gpu_mw=80 if arm == "F" else 100,
                    )
                )
        energy = [
            dict(arm=k, gpu_mj=90 if k == "F" else 100, gpu_mw=90 if k == "F" else 100)
            for _ in range(8)
            for k in "SF"
        ]

        def score():
            return report.difference(rows, energy, "S", "F")

        self.assertTrue(score()["consistent"])
        energy[1]["gpu_mj"] = 120
        self.assertTrue(score()["consistent"])
        energy[3]["gpu_mj"] = 120
        self.assertFalse(score()["consistent"])
        energy[1]["gpu_mj"] = 90
        orders = run.order()
        for r in rows:
            if r["arm"] == "F":
                order = orders[(r["round"] - 1) * 64 + r["piece"]]
                if order.index("F") < order.index("S"):
                    r["gpu_mw"] = 101
        self.assertLess(score()["median_mw"], 0)
        self.assertFalse(score()["consistent"])
