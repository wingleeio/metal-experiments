"""Ensure workload changes are only charged to the corresponding rendering path."""

import csv
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surface.original import run, report, precise


class RetainedComparison(unittest.TestCase):
    def test_latin_square_balances_order_and_neighbors(self):
        plan = list(run.plan())
        self.assertEqual(32, len(plan))
        orders = ["".join(arm for n, arm in plan if n == i) for i in range(1, 9)]
        self.assertTrue(all(sorted(s) == list("ABCD") for s in orders))
        for position in zip(*orders):
            self.assertEqual(Counter(position), Counter("AABBCCDD"))
        pairs = Counter(a + b for s in orders for a, b in zip(s, s[1:]))
        self.assertEqual(len(pairs), 12)
        self.assertEqual(set(pairs.values()), {2})

    def test_precise_clock_preserves_the_original_baseline(self):
        before = run.BENCH, run.FILES
        with precise.clock_variant():
            self.assertEqual(run.BENCH.parent.name, "precise")
            self.assertTrue(all(f in run.FILES for f in before[1]))
            self.assertIn("surface/original/precise.patch", run.FILES)
        self.assertEqual(before, (run.BENCH, run.FILES))
        for arm in "BCD":
            name = f"{arm}.images.csv"
            self.assertEqual(
                (run.HERE / "data" / name).read_bytes(), (run.HERE / "precise" / name).read_bytes()
            )

    def test_images_and_accounting(self):
        data = run.sequences()
        self.assertEqual(data["A"], data["B"])
        self.assertTrue(all(not q & 65535 for _, q in data["A"][1]))
        self.assertEqual(len({v[0] for v in data.values()}), 1)
        self.assertEqual([len(data[k][1]) for k in "ABCD"], [830, 830, 1093, 1091])
        self.assertEqual(set(run.validation(run.HERE / "data", data)), set("BCD"))
        with (run.HERE / "data/trials.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(sum(int(t["count"]) for t in rows), 30752)
        self.assertEqual([(int(r["block"]), r["arm"]) for r in rows], list(run.plan()))

    def test_rejects_duplicate_or_missing_measurement(self):
        rows = []
        for i, (block, key) in enumerate(run.plan()):
            code, shape = run.ARM[key]
            rows.append(
                dict(
                    index=i,
                    block=block,
                    arm=key,
                    code=code,
                    shape=shape,
                    **{field: 1 if key == "B" else 2 for field in report.FIELDS},
                )
            )
        out = report.tables(rows)["changes.csv"]
        pair = [row for row in out if row["reference"] == "A" and row["target"] == "B"]
        self.assertTrue(pair)
        self.assertTrue(all(r["paired_pct"] == -50 and r["lower"] == 8 for r in pair))
        with self.assertRaises(AssertionError):
            report.tables(rows[:-1])
        with self.assertRaises(AssertionError):
            report.tables(rows + rows[:1])

    def test_bad_reference_cannot_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "B.images.csv"
            source = (run.HERE / "data" / path.name).read_bytes()
            path.write_bytes(source.replace(b",0,0\n", b",1,2\n", 1))
            self.assertNotEqual(path.read_bytes(), source)
            with self.assertRaises(AssertionError):
                run.validation(Path(folder), run.sequences())
