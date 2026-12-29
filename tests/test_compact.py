"""The saved benchmark compares the same submitted pixels, including retries."""

from collections import Counter
import csv
import itertools
from pathlib import Path
import tempfile
import unittest

from surface.compact import inputs, run, report, load


class CompactStudy(unittest.TestCase):
    def test_all_positions_and_orders(self):
        for scene, (_, count, _, _) in inputs.CASES.items():
            _, sequence = inputs.positions(scene)
            self.assertEqual(len(sequence), count)
            self.assertEqual(len(inputs.encoded(scene).splitlines()), count + 1)
            orders = [
                tuple(code for b, s, code in run.plan() if s == scene and block == b)
                for block in range(1, 5)
            ]
            self.assertEqual(load.order(scene), "I" + "I".join("".join(o) for o in orders) + "I")
            for column in zip(*orders):
                self.assertEqual(set(column), set("MLSD"))
            self.assertEqual(
                Counter(pair for row in orders for pair in zip(row, row[1:])),
                Counter(itertools.permutations("MLSD", 2)),
            )

    def test_edited_position_or_changed_channel_fails(self):
        path = run.HERE / "data" / "edge.images.csv"
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(run.check_images("edge", path)["steps"], len(rows))
        with tempfile.TemporaryDirectory() as tmp:
            for field in ("q16", "linear_diff", "short_diff", "direct_diff"):
                copy = [dict(rows[0], **{field: "1"}), *rows[1:]]
                test = Path(tmp) / "tampered.csv"
                with test.open("w", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=list(rows[0]))
                    w.writeheader()
                    w.writerows(copy)
                with self.assertRaises(AssertionError):
                    run.check_images("edge", test)

    def test_process_memory_distinct_from_table_bytes(self):
        data = report.reconstruct(run.HERE / "data")
        self.assertEqual(len(data["trials.csv"]), 32)
        for r in data["trials.csv"]:
            self.assertGreater(r["end_mib"] * report.MIB, r["target_bytes"] + r["resource_bytes"])
            self.assertEqual(r["count"], inputs.CASES[r["scene"]][1])
        selected = [
            r
            for r in data["paired.csv"]
            if r["baseline"] == "M" and r["code"] == "S" and r["metric"] == "table_bytes"
        ]
        self.assertEqual(len(selected), 2)
        self.assertTrue(all(r["lower"] == 4 for r in selected))

    def test_batches_repeat_whole_sequence(self):
        data = load.reconstruct(run.HERE / "throughput", run.HERE / "data")
        for b in data["blocks.csv"]:
            if b["code"] == "I":
                self.assertEqual(b["passes"], 0)
                self.assertIsNone(b["gpu_uj"])
            else:
                self.assertEqual(b["passes"], 16 * inputs.CASES[b["scene"]][1])
                self.assertAlmostEqual(b["gpu_mw"] * 1000, b["gpu_uj"] * b["passes_per_s"])
