import unittest
from surface.arrival.power import report
from surface.relay.packets import grid, script


class InputPower(unittest.TestCase):
    def test_balanced_independent_assignment(self):
        order = report.schedule()
        self.assertEqual(len(order), 1024)
        self.assertNotEqual(
            order, [s.translate(str.maketrans("Jj", "Rr")) for s in report.stats.run.order()]
        )
        for i in range(64):
            batch = order[i::64]
            self.assertEqual([s.upper() for s in batch].count("SRRS"), 8)
            self.assertEqual([s.upper() for s in batch].count("RSSR"), 8)
            for k in "SsRr":
                self.assertEqual(sorted(t.index(k) for t in batch), sorted(list(range(4)) * 4))

    def test_one_opportunity_for_every_contact(self):
        contacts = script("continuous")
        groups = {tick: idx for tick, idx, *_ in grid("continuous")}
        last = 0
        for i in range(64):
            tick = 9 + 27 * (i + 1)
            n = groups[tick]
            for due, _, _, _ in contacts[last:n]:
                self.assertLess((tick - 27) * 1000000, due * 120)
                self.assertLessEqual(due * 120, tick * 1000000)
            last = n
        self.assertEqual(last, 1129)

    def test_equal_time_centers_for_every_order(self):
        for seq in set(report.schedule()):
            rows = [
                dict(
                    seq=1,
                    client=k,
                    arm=k.upper(),
                    frames=27,
                    piece=7,
                    round=1,
                    seconds=0.25,
                    gpu_mw=1500 + i * 20,
                    gpu_mj=(1500 + i * 20) / 4,
                    gpu_ms=2,
                    cpu_ms=5,
                )
                for i, k in enumerate(seq)
            ]
            r = next(report.stats.group(rows, "R"))
            self.assertEqual(r["delta_mw"], 0)
            self.assertEqual(r["delta_mj"], 0)
