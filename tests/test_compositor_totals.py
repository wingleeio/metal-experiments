import unittest
from surface.replica.diagnose import crossing, paired


class CompletionMilestones(unittest.TestCase):
    def test_separate_arrival_from_work(self):
        r = dict(
            arrive=1, begin=2, producer=3, app_start=4, app_end=5, composition=6, ca_start=7, ca_end=8
        )
        self.assertEqual(crossing(r, 0.5, 0.25), "previous")
        for i, k in enumerate(
            ("arrival", "slot", "host", "start", "producer", "between", "between", "compositor")
        ):
            self.assertEqual(crossing(r, 0, i + 0.5), k)
        self.assertIsNone(crossing(r, 0, 8))
        r.update(app_start=0, app_end=0)
        self.assertEqual(crossing(r, 0.5, 5.5), "host")
        self.assertEqual(crossing(r, 0.5, 6.5), "start")

    def test_all_four_is_a_joint_count(self):
        rows = []
        for i in range(8):
            for a in "ASBF" if i % 2 else "FBSA":
                up = a == "B"
                rows.append(
                    dict(
                        block=str(i + 1),
                        index=len(rows) + 1,
                        arm=a,
                        cpu_ms=1 if up else 2,
                        gpu_ms=1 if up else 2,
                        cpu_with_setup_ms=2,
                        gpu_with_paint_ms=2,
                        end_mib=1 if up and i < 6 else 2,
                        gpu_mw=1 if up and i >= 2 else 2,
                        process_mj=1 if up and i > 4 else 2,
                    )
                )
        test = next(r for r in paired(rows) if r["reference"] == "S" and r["target"] == "B")
        self.assertEqual(test["four"], 4)
        self.assertEqual(test["five"], 1)
        self.assertEqual(test["including_setup"], 0)
