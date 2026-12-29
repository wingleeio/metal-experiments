import unittest
from surface.arrival.narrow import scan


class NarrowSampling(unittest.TestCase):
    @staticmethod
    def pixel(i, q, code, num=None, diff=0):
        return dict(
            i=i,
            q16=q,
            sha256=f"{code:064x}",
            numerator=q % 65536 if num is None else num,
            denominator=65536,
            different=int(diff > 0),
            max_error=diff,
        )

    def compare(self, rows, reference=None):
        return scan.stats(rows, [row["q16"] for row in rows], 2, "41c", "test", reference)

    def test_integer_is_exact_and_fraction_is_bounded(self):
        rows = [self.pixel(0, 0, 1), self.pixel(1, 32768, 2, diff=1), self.pixel(2, 65536, 3)]
        self.assertEqual(self.compare(rows)["failures"], 0)
        for index, err in [(0, 1), (1, 2)]:
            altered = rows.copy()
            altered[index] = self.pixel(index, index * 32768, 2, diff=err)
            result = self.compare(altered)
            self.assertEqual((result["failures"], result["first"]), (1, index * 32768))

    def test_crossing_a_wrap_and_missing_an_increment(self):
        rows = [self.pixel(0, 3072 * 65536 - 8192, 1), self.pixel(1, 8192, 2)]
        self.assertEqual(self.compare(rows, rows)["reverse"], 0)
        copy = [rows[0], self.pixel(1, 8192, 1)]
        result = self.compare(copy, rows)
        self.assertEqual((result["stopped"], result["failures"]), (1, 1))

    def test_projection_and_direction_are_independent(self):
        ref = [self.pixel(0, 10000, 1), self.pixel(1, 10010, 2)]
        rows = [self.pixel(0, 10000, 3, 10200), self.pixel(1, 10010, 4, 9810)]
        result = self.compare(rows, ref)
        self.assertLess(result["peak_px"], 0.004)
        self.assertEqual(result["reverse"], 1)

    def test_retained_layer_count(self):
        self.assertEqual(scan.layers("03s"), 4)
        self.assertEqual(scan.layers("41c"), 8)
        self.assertEqual(scan.layers("41s"), 18)
        self.assertEqual(scan.layers("23s"), 20)
