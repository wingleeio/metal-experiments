"""Adversarial gate checks for the bounded retained image."""

import copy
import unittest
from surface.bands import run


class CompressedPage(unittest.TestCase):
    def test_physical_layout(self):
        r = "width 1531 storage 907 bands 4 bytes 11419648 432-568 632-800 864-1032 1088-1248"
        self.assertEqual(run.layout(r, 1531, 4)["columns"], 907)
        for a, b in (
            ("907", "908"),
            ("432-568", "432-632"),
            ("11419648", "800"),
            ("632-800", "633-801"),
            ("864-1032", "752-920"),
            ("bands 4", "bands 3"),
        ):
            with self.assertRaises(AssertionError):
                run.layout(r.replace(a, b), 1531, 4)
        with self.assertRaises(AssertionError):
            run.layout(r, 1531, 2)

    def test_inexact_pixels_reversal_and_hold(self):
        positions = [(0.0, 0), (0.1, 32768), (0.2, 65536)]
        reference = [
            dict(
                i=i,
                q16=q,
                max_error=0,
                different=0,
                sha256=("%02x" % i) * 32,
                numerator=q % 65536,
                denominator=65536,
            )
            for i, (_, q) in enumerate(positions)
        ]
        self.assertEqual(run.quality(reference, reference, positions, 1, 1)["integer"], 2)
        for index, change in (
            (0, dict(max_error=1, different=1)),
            (1, dict(numerator=33031)),
            (1, dict(denominator=0)),
            (1, dict(sha256=reference[0]["sha256"])),
            (1, dict(different=1, max_error=3)),
            (2, dict(sha256="ff" * 32)),
        ):
            data = copy.deepcopy(reference)
            data[index].update(change)
            with self.assertRaises(AssertionError):
                run.quality(data, reference, positions, 1, 1)
        data = copy.deepcopy(reference)
        data[1]["sha256"] = "a5" * 32
        self.assertEqual(run.quality(data, reference, positions, 1, 1)["hash_differences"], 1)
        seq = [(0.0, 32768), (0.01, 32769)]
        # Each error is below 0.004 px. Together they reverse the requested step.
        reference = [
            dict(
                i=i,
                q16=q,
                max_error=1,
                different=1,
                sha256=("%02x" % i) * 32,
                numerator=q,
                denominator=65536,
            )
            for i, (_, q) in enumerate(seq)
        ]
        data = copy.deepcopy(reference)
        data[0]["numerator"] += 200
        data[1]["numerator"] -= 200
        with self.assertRaises(AssertionError):
            run.quality(data, reference, seq, 1, 1)
