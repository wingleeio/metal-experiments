"""Exercise the timing comparison, shape constraints and image identity gates."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surface.tile import confirm, package, rank, report, search, sustain


class DispatchTests(unittest.TestCase):
    def test_all_shapes_have_a_reversed_order(self):
        for block in (1, 3, 5):
            order = rank.schedule(block)
            self.assertEqual(len(set(order)), 30)
            self.assertEqual(rank.schedule(block + 1), order[::-1])
        for page in search.PAGES:
            s = sustain.order(page).replace("I", "")
            self.assertEqual(s.count("D"), 8)
            self.assertEqual(s.count("M"), 8)
            self.assertEqual(s[::2].count("M"), 4)
            self.assertTrue(all(a != b for a, b in zip(s[::2], s[1::2])))

    def test_each_arm_holds_each_order_position(self):
        for page in search.PAGES:
            rows = [entry for entry in confirm.plan() if entry[1] == page]
            orders = ["".join(r[2] for r in rows if r[0] == block) for block in range(1, 7)]
            self.assertEqual(set(orders), set(confirm.ORDERS))
            self.assertTrue(all(sorted(s) == ["A", "A", "B", "B", "C", "C"] for s in zip(*orders)))

    def test_rank_and_alternate_schedule(self):
        pick = rank.verify(search.HERE / "screen")
        self.assertEqual((pick["code"], pick["shape"]), ("D", 6))
        self.assertEqual((pick["x"], pick["y"]), search.SHAPES[6])
        values = confirm.sequences()
        for scene in search.PAGES:
            control = values[scene, "A"]
            chosen = values[scene, "B"]
            taper = values[scene, "C"]
            self.assertEqual(control, chosen)
            self.assertEqual(control[0], taper[0])
            self.assertEqual(len(chosen[1]) - 2, len(taper[1]))
            want = confirm.expected(scene, "C", taper)
            self.assertEqual(len(want.splitlines()), 1 + len(taper[1]))
            self.assertTrue(all(r.endswith(b",0,0,0") for r in want.splitlines()[1:]))
        self.assertEqual(sum(r["steps"] for r in confirm.images(values, pick, False)), 6636)

    def test_report_keeps_matched_pairs(self):
        rows = []
        for i, (block, scene, arm) in enumerate(confirm.plan()):
            rows.append(
                dict(
                    index=i,
                    block=block,
                    scene=scene,
                    arm=arm,
                    **{k: 100 if arm == "A" else 95 for k in report.METRICS},
                )
            )
        out = list(report.paired(rows, "cards", "A", "B"))
        self.assertEqual(len(out), len(report.METRICS))
        self.assertTrue(all(r["pairs"] == r["lower"] == 6 and r["paired_pct"] == -5 for r in out))
        with self.assertRaises(AssertionError):
            list(report.paired(rows[1:], "list", "A", "B"))
