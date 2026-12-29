import unittest
from surface.relay import packets
from surface.relay.paired import package, report, stalls


class Overlap(unittest.TestCase):
    def test_same_clock_and_no_lookahead(self):
        with package.overlap():
            tests = packets.selected()
        active = packets.active(tests["continuous-0"])
        self.assertEqual(len(active), 1215)
        self.assertEqual(sum(bool(r["H"]["keys"]) for r in active), 982)
        self.assertEqual(sum(r["H"]["keys"] > 1 for r in active), 25)
        total = behind = 0
        for label, data in tests.items():
            latest = -1
            past_delay = False
            for i, r in enumerate(data):
                x = r["H"]
                if not r["blocked"]:
                    latest = r["idx"]
                    if not r["packet"][4] & 1:
                        past_delay = False
                    continue
                self.assertEqual(x["seen"], latest)
                self.assertFalse(x["keys"])
                self.assertFalse(r["B"]["keys"])
                if x["seen"] != r["idx"]:
                    past_delay = True
                    continue
                if label.endswith("overlap") or r["reference"] == data[i - 1]["reference"]:
                    continue
                total += 1
                self.assertNotEqual(x["q"], data[i - 1]["H"]["q"])
                if x["q"] != r["reference"]:
                    self.assertTrue(past_delay)
                    self.assertTrue(label.endswith("-50"))
                    behind += 1
        self.assertEqual((total, behind), (361, 19))

    def test_pixels_must_move_in_the_desired_direction(self):
        # A change at the same location, or one with the wrong direction,
        # must not be counted as useful motion.
        def analyze(q, sha):
            a = dict(tick=1, reference=3 * 65536, blocked=False, B=dict(q=3 * 65536))
            b = dict(tick=2, reference=4 * 65536, idx=1, blocked=True, B=dict(q=q, seen=1, keys=0))

            def image(y, k):
                return dict(q16=y, sha256=k, numerator=0, denominator=1)

            return stalls.counters(
                "fixture", "B", [a, b], [image(3 * 65536, "a"), image(q, sha)], {2: "b"}
            )[0]

        self.assertFalse(analyze(3 * 65536, "c")["motion"])
        self.assertFalse(analyze(2 * 65536, "c")["motion"])
        self.assertFalse(analyze(4 * 65536, "a")["motion"])
        self.assertTrue(analyze(4 * 65536, "b")["motion"])
        self.assertTrue(analyze(5 * 65536, "c")["motion"])
        self.assertFalse(analyze(5 * 65536, "c")["same_image"])

    def test_power_decision(self):
        def check(losses=(), large=()):
            trials = []
            for i, (b, k, _) in enumerate(report.suite.schedule(), 1):
                mw = 100 if k != "J" else 150 if b in large else 101 if b in losses else 98
                trials.append(
                    dict(
                        block=b,
                        index=i,
                        arm=k,
                        seconds=1,
                        gpu_mj=mw,
                        gpu_mw=mw,
                        cpu_ms=1,
                        gpu_ms=1,
                        end_mib=1,
                        process_mj=1,
                        updates=1,
                        layer_update_p99_us=1,
                    )
                )
            return next(
                r for r in report.compare(trials) if r["reference"] == "B" and r["target"] == "J"
            )

        self.assertTrue(check([1])["consistent"])
        self.assertFalse(check([1, 2])["consistent"])
        bad = check(large=[1])
        self.assertEqual(bad["lower_energy"], 7)
        self.assertLess(bad["median_mw"], 0)
        self.assertGreater(bad["pooled_mw"], 0)
        self.assertFalse(bad["consistent"])
