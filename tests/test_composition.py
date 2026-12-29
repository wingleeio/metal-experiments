"""Check that comparisons include every update and preserve the blocking order."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from surface.composition import report, run


class Composition(unittest.TestCase):
    def test_arms_share_offsets_timing_and_phase(self):
        s = run.inputs()
        self.assertEqual(s["A"], s["B"])
        self.assertEqual(s["C"], s["D"])
        self.assertEqual(s["A"][0], s["D"][0])
        self.assertEqual(len(s["D"][1]) - len(s["A"][1]), 261)
        schedule = list(run.schedule())
        self.assertEqual(len(schedule), 32)
        for k in "ABCD":
            self.assertEqual(sorted(p for _, a, p in schedule if a == k), list(range(8)))
        for i in range(1, 9):
            block = [(k, p) for b, k, p in schedule if b == i]
            self.assertEqual(sorted(a for a, _ in block), list("ABCD"))
            self.assertEqual(len({p for _, p in block}), 1)

    def test_repeats_and_wrap_in_both_directions(self):
        with TemporaryDirectory() as d:
            f = Path(d)
            for k in "ABCD":
                lines = ["q16,sha256,numerator,denominator"]
                for q, a, b in [(3071, 1, 1), (0, 2, 2), (3071, 3, 3), (3070, 4, 3), (3070, 4, 4)]:
                    lines.append(f"{q << 16},{a if k in 'AC' else b},0,1")
                (f / (k + ".images.csv")).write_text("\n".join(lines))
            for result in report.comparison(f):
                self.assertEqual(result["new_offsets"], 3)
                self.assertEqual(result["extra_repeats_at_new_offsets"], 1)
                self.assertEqual(result["additional_changes_at_same_offset"], 1)
                self.assertEqual(result["reversed_over_004"], 0)

    def test_block_changes_use_matched_observations(self):
        rows = []
        for i, (block, arm, phase) in enumerate(run.schedule(), 1):
            r = dict.fromkeys(report.METRICS, 1)
            r.update(arm=arm, phase=phase, index=i, block=block)
            a, b = [(1, 3), (3, 1), (4, 2), (10, 5)][(block - 1) % 4]
            r["cpu_ms"] = a if arm == "A" else b
            rows.append(r)
        changes = report.tables(rows)["changes.csv"]
        change = next(
            c
            for c in changes
            if c["reference"] == "A" and c["target"] == "D" and c["metric"] == "cpu_ms"
        )
        self.assertEqual(change["lower"], 6)
        self.assertEqual(change["paired_pct"], -50.0)
