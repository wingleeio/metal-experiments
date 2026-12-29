"""Do not give unobserved GPU work or unsafe buffer reuse a passing score."""

import csv
import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from surface.retire import run, report


class SharedCompletion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = run.HERE / "data"
        cls.tape = run.schedules()["cards"]
        cls.refs = run.references("cards", cls.tape)

    def example(self, key):
        name = "cards-" + key + "-1"
        meta = json.loads((self.folder / (name + ".json")).read_text())
        with gzip.open(self.folder / (name + ".csv.gz"), "rt") as f:
            rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]
        return meta, rows

    def test_cost_boundaries(self):
        for key in run.CONFIG:
            m, r = self.example(key)
            data = report.inspect(m, r, self.tape, self.refs)
            self.assertEqual(data["gpu_feedback_ms"] is None, key in "BD")
            self.assertEqual(data["dispatch_ms"] is None, key in "AB")
            self.assertEqual(data["count"], 1091)
            self.assertGreater(data["instructions"], 0)

    def test_cannot_observe_a_future_commit(self):
        m, r = self.example("B")
        r[0]["observed"] = 17.0
        with self.assertRaises(AssertionError):
            report.inspect(m, r, self.tape, self.refs)

    def test_no_slot_may_be_reused_before_completion(self):
        m, r = self.example("B")
        r[1]["slot"] = 0
        r[1]["observed"] = 16
        with self.assertRaises(AssertionError):
            report.inspect(m, r, self.tape, self.refs)
        m, r = self.example("A")
        r[0]["feedback"] = m["drained"]
        with self.assertRaises(AssertionError):
            report.inspect(m, r, self.tape, self.refs)

    def test_no_free_zero_or_invalid_endpoint(self):
        for key in "CD":
            m, r = self.example(key)
            r[-1]["tick1"] = r[-1]["tick0"]
            with self.assertRaises(AssertionError):
                report.inspect(m, r, self.tape, self.refs)
            m, r = self.example(key)
            m["end1"][1] = "0" * 64
            with self.assertRaises(AssertionError):
                report.inspect(m, r, self.tape, self.refs)

    def test_even_order(self):
        for s in run.PAGES:
            orders = [
                "".join(k for i, scene, k in run.plan() if i == block and scene == s)
                for block in range(1, 9)
            ]
            self.assertEqual(orders, orders[::-1])
            for ordinal in zip(*orders):
                self.assertEqual(sorted(ordinal), list("AABBCCDD"))
