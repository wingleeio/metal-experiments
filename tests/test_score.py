from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))
from score import power, path, displacement


class TestScoring(unittest.TestCase):
    def test_power(self):
        def s(a, b, e):
            return dict(start=a, end=b, gpu_mj=e, alt_gpu_mj=0, cpu_mj=1, dram_mj=2)

        r = power([s(-0.1, 0.05, 9000), s(0.05, 0.55, 50), s(0.55, 0.95, 40), s(0.95, 1.1, 9000)], 0, 1)
        self.assertAlmostEqual(r["gpu_mw"], 100)
        self.assertNotIn("alt_gpu_mw", r)
        with self.assertRaises(ValueError):
            power([s(0.2, 0.7, 40)], 0, 1)
        with self.assertRaises(ValueError):
            power([s(0, 0.5, 1), s(0.6, 1, 2)], 0, 1)

    def test_path(self):
        self.assertAlmostEqual(path(0, 500, True), 0)
        self.assertEqual(path(0.818, 600, True), path(0.967, 600, True))
        self.assertAlmostEqual(path(0.3, 120, True), path(1.5, 120, True))
        self.assertEqual(path(1.93, 600, True), 0)
        self.assertEqual(displacement(1, 3071), 2)
        self.assertEqual(displacement(3071, 1), -2)


if __name__ == "__main__":
    unittest.main()
