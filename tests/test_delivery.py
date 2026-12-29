from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import gzip
import json
import unittest

from surface.arrival.cost import actions, package
from surface.relay.packets import script
from surface.tile.search import sha


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = script("continuous")
        cls.tapes = package.inputs()

    def record(self, directory, k, *, late=0, dropped=0, wrong=0):
        # A clock fixture for the log validator. No performance claims.
        root = Path(directory)
        receipts = root / f"events-{k}-1.csv.gz"
        frames = root / f"{k}-1.csv.gz"
        with gzip.open(receipts, "wt") as a, gzip.open(frames, "wt") as b:
            e = csv.writer(a)
            r = csv.writer(b)
            e.writerow("id due_us arrive returned action planned_tick".split())
            r.writerow("accepted q16 arrive returned producer layer action ca_end".split())
            i = 0
            prev = 0
            for tick, q, packet, kind in self.tapes[k][1]:
                n, t, position, flags, paused = packet
                before = kind == 2 and k == "R"
                date = tick / 120
                while i < n:
                    due, _, _, f = self.data[i]
                    i += 1
                    start = max(due / 1.0e6, prev)
                    prev = max(start + 0.000001, date + 0.0001 if i == late else 0)
                    arm = before and i == n
                    if i != dropped:
                        e.writerow(
                            (
                                i,
                                due,
                                start,
                                prev,
                                2 if arm else int(not f & 1),
                                tick + int(i == wrong) if arm else 0,
                            )
                        )
                begin = max(prev, date)
                prev = begin + 0.000012
                r.writerow(
                    (
                        n,
                        q,
                        begin,
                        prev,
                        begin,
                        begin + 0.000005,
                        kind if flags & 1 and not before else 0,
                        prev + 0.00006,
                    )
                )
        (root / f"{k}-1.json").write_text(
            json.dumps(dict(begin=0.076, ticks=2000000, rate=24000000, event_sha256=sha(receipts)))
        )
        return actions.mutations(root, 1, k, self.tapes[k], self.data)

    def test_every_contact_including_superseded(self):
        with TemporaryDirectory() as d:
            data = [self.record(d, k) for k in "SBJR"]
            self.assertEqual([row["updates"] for row in data], [1215, 1455, 1222, 1222])
            self.assertEqual([row["curves_before"] for row in data], [0, 0, 0, 25])
            self.assertEqual([row["callbacks"] for row in data], [659, 659, 426, 401])
            self.assertTrue(all(r["contacts"] == 796 for r in data))

    def test_late_receipt_does_not_earn_credit(self):
        with TemporaryDirectory() as d:
            r = self.record(d, "R", late=66)
            self.assertEqual(r["receipt_installs"], 25)
            self.assertEqual(r["curves_before"], 24)
            self.assertLess(r["min_lead_us"], 0)

    def test_missing_or_misdirected(self):
        with TemporaryDirectory() as d:
            for change in (dict(dropped=37), dict(wrong=66)):
                with self.subTest(change=change), self.assertRaises(AssertionError):
                    self.record(d, "R", **change)
