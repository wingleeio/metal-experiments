import unittest
from surface.balance import run, report


class Balance(unittest.TestCase):
    def test_two_of_each_arm_in_both_orders(self):
        schedule = run.order()
        self.assertEqual(len(schedule), 16 * 64)
        for piece in range(64):
            trial = schedule[piece::64]
            self.assertEqual(sum(x.upper() == "SJJS" for x in trial), 8)
            self.assertEqual(sum(x.upper() == "JSSJ" for x in trial), 8)
            for name in run.CLIENTS:
                self.assertEqual(sorted(x.index(name) for x in trial), sorted(list(range(4)) * 4))

    def sample(self, active=12, idle=0.0, drift=0.0, replicate=0.0):
        windows = []
        for j, seq in enumerate(run.order()[:2]):
            for i, k in enumerate(seq):
                baseline = 310.0 + drift * i
                power = (
                    baseline
                    - (active if j == 0 else idle) * (k.upper() == "J")
                    + replicate * (k == "s")
                )
                windows.append(
                    dict(
                        round=1,
                        piece=j,
                        frames=5 if j == 0 else 0,
                        seq=j,
                        client=k,
                        arm=k.upper(),
                        seconds=0.25,
                        cpu_ms=1,
                        gpu_ms=0.2,
                        gpu_mw=power,
                        gpu_mj=power * 0.25,
                    )
                )
        return list(report.group(windows))

    def test_linear_drift_and_no_work(self):
        a, b = self.sample(drift=150.0)
        self.assertEqual(a["delta_mw"], -12.0)
        self.assertEqual(b["delta_mw"], 0.0)
        self.assertEqual(a["delta_mj"], -3.0)
        self.assertEqual(b["delta_mj"], 0.0)
        self.assertEqual(self.sample(replicate=24)[0]["redraw_control_mw"], 24.0)

    def test_randomization_uses_order_assignment(self):
        def mock(disturbance):
            return [
                dict(
                    piece=i % 4,
                    first=key[0].upper(),
                    delta_mw=(-1.0 if not disturbance or key[0].upper() == "S" else 1.0),
                )
                for i, key in enumerate(run.order())
                if i % 64 < 4
            ]

        self.assertLess(report.permutation(mock(False)), 0.01)
        # A fixed timing advantage for the middle two places is independent of code.
        self.assertEqual(report.permutation(mock(True)), 1.0)
