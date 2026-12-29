from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from surface.arrival import clock, interrupt


class ArrivalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = TemporaryDirectory()
        cls.bin = clock.compile_native(Path(cls.work.name))

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def test_contact_and_replacement_in_one_interval(self):
        rows = interrupt.exercise(self.bin)
        self.assertEqual(len(rows), 672)
        self.assertEqual(rows[-1]["R"]["early"], 22)

    def test_real_input_delivery_and_callback_gates(self):
        plans = [
            clock.timeline("continuous", delay=d, where=k)
            for d, k in [(0, "lead"), (20, "lead"), (50, "lead"), (50, "before")]
        ]
        normal, lead, long, unseen = clock.evaluate(plans, self.bin)
        self.assertTrue(all(r["J"]["q"] == r["R"]["q"] for r in normal))
        self.assertLess(normal[-1]["R"]["callbacks"], normal[-1]["J"]["callbacks"])
        self.assertEqual(normal[-1]["R"]["mutations"], normal[-1]["J"]["mutations"])
        self.assertTrue(all(r["R"]["q"] == v["J"]["q"] for r, v in zip(lead, normal)))
        self.assertTrue(any(r["J"]["q"] != v["J"]["q"] for r, v in zip(lead, normal)))
        self.assertTrue(any(r["R"]["q"] != v["J"]["q"] for r, v in zip(long, normal)))
        for a, b in zip(unseen, normal):
            for k in "JR":
                self.assertLessEqual(a[k]["accepted"], a["available"])
                self.assertLessEqual(a["available"], b["available"])
                if a["blocked"]:
                    self.assertFalse(a[k]["call"])
        self.assertTrue(any(a["available"] < b["available"] for a, b in zip(unseen, normal)))

    def test_clock_shift_never_predicts_input(self):
        for kind in ("lead", "before", "after"):
            for name in ("continuous", "mixed"):
                for phase in (0, 2083, 4166, 6250, 8333):
                    original = clock.packets.script(name)
                    schedule = clock.timeline(name, phase, 50, kind)
                    windows = clock.gates(original, phase, 50, kind)
                    events = [r for r in schedule if r[0]]
                    self.assertEqual(len(events), len(original))
                    for raw, (_, t, i, stamp, q, f) in zip(original, events):
                        self.assertEqual(raw, original[i - 1])
                        self.assertEqual((stamp, q, f), raw[1:])
                        self.assertGreaterEqual(t, (raw[0] - phase) * 120)
                        self.assertFalse(any(lo <= t < hi for lo, hi in windows))
