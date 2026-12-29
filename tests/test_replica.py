import itertools
import unittest
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "surface" / "replica"))
from surface.replica import suite, package


class PortableCompositor(unittest.TestCase):
    def test_same_workload_and_order(self):
        schedule = list(suite.schedule())
        arms = suite.ARMS
        self.assertEqual(len(schedule), 32)
        self.assertEqual(set(suite.PHASES), set(range(8)))
        pairs = Counter()
        for b in range(1, 9):
            block = [a for i, a, p in schedule if i == b]
            self.assertEqual(sorted(block), sorted(arms))
            self.assertEqual({p for i, a, p in schedule if i == b}, {suite.PHASES[b - 1]})
            pairs.update(zip(block, block[1:]))
        self.assertEqual(pairs, Counter({p: 2 for p in itertools.permutations(arms, 2)}))

    def test_meter_start_must_precede_timing(self):
        old = package.launcher(archived=True)
        new = package.launcher()
        self.assertIn(b"stop = time.monotonic() + 10", old)
        self.assertIn(b"stop = time.monotonic() + 60", new)
        mark = b"for i, (block, arm, phase)"
        self.assertIn(b"No timed replay started", new.split(mark)[0])
        self.assertEqual(new.split(mark)[1], old.split(mark)[1])

    def test_offscreen_bundle(self):
        names = set(package.SOURCES) | set(package.RELOCATED.values())
        for path in names:
            self.assertNotIn(
                path, {"src/main.m", "build/tile/main.m", "lab/manual.py", "lab/display.m"}
            )
            if path.endswith(".m") and not path.startswith("build/"):
                b = (package.ROOT / path).read_bytes()
                for token in (
                    b"[NSApplication sharedApplication]",
                    b"[NSWindow alloc]",
                    b"[CAMetalDisplayLink ",
                ):
                    self.assertNotIn(token, b)
        for name, data in [("shared.py", package.shared()), ("runcheck.py", package.launcher())]:
            compile(data, name, "exec")
