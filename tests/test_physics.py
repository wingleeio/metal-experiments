"""Contract checks for the observers. None of these inputs count as measurements."""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lab"), str(ROOT / "physics")]
import inspect_scroll as inspector
import wheel_fields as wheel


def packet(us, delta, offset, phase=4, momentum=0, sequence=1, integer=None):
    return dict(
        delivery_us=us,
        event_us=us - 100,
        phase=phase,
        momentum=momentum,
        offset_q16=offset * 65536,
        precise=1,
        flags=3 if momentum else 2,
        has_cg=1,
        continuous=1,
        scroll_count=sequence,
        integer_x=0,
        integer_y=delta if integer is None else integer,
        app_x=0,
        app_y=delta,
        double_x=0,
        double_y=delta,
    )


def report(p, us, y):
    return dict(
        actual=us / 1e6,
        input=p["event_us"] / 1e6,
        event_flags=p["flags"],
        visual_offset=y,
        source_offset=p["offset_q16"] / 65536,
        commit=1,
        shown=1,
    )


class ObserverTests(unittest.TestCase):
    def test_direction_change_and_coast_catch(self):
        events = [
            packet(2000, -1, 2),
            packet(12000, 1, 0),
            packet(22000, -2, 4, 0, 4),
            packet(32000, 0, 4, 32),
            packet(42000, 0, 4, 1),
            packet(52000, 1, 2),
        ]
        self.assertEqual(wheel.reversals(events), [(1, 1, "within", -1), (3, 5, "recatch", -1)])
        frames = [
            report(events[0], 9000, 2),
            report(events[1], 17000, 0),
            report(events[2], 29000, 1),
            report(events[2], 34000, 2),
            report(events[3], 41000, 4),
            report(events[5], 61000, 2),
        ]
        a, b = wheel.correlate(events, frames, 0, 0.2)
        self.assertAlmostEqual(a["response_ms"], 5)
        self.assertEqual((b["old_queued_px"], b["opposed_after_contact_px"]), (1, 2))
        self.assertAlmostEqual(b["response_ms"], 9)
        self.assertEqual(wheel.correlate(events, frames[:-1], 0, 0.2)[1]["observed"], 0)

    def test_no_credit_for_dropped_or_ambiguous(self):
        a, b = packet(2000, -1, 2), packet(12000, 1, 0)
        frames = [report(a, 9000, 2), report(b, 17000, 0)]
        self.assertEqual(wheel.correlate([a, b, b], frames, 0, 0.2)[0]["ambiguous"], 1)
        frames[-1]["actual"] = 0
        self.assertEqual(wheel.correlate([a, b], frames, 0, 0.2)[0]["observed"], 0)
        with self.assertRaises(ValueError):
            wheel.correlate([], frames, 0, 0.2)

    def test_separate_gestures_and_controls(self):
        self.assertEqual(
            wheel.reversals([packet(1000, -1, 2), packet(2000, 0, 2, 8), packet(8000, 1, 0, 1)]), []
        )
        self.assertEqual(wheel.reversals([packet(1000, -1, 2, 0, 4), packet(200000, 1, 0, 1)]), [])
        self.assertEqual(
            wheel.reversals([packet(1000, -1, 2, 0, 4), packet(2500, 0, 2, 16), packet(2900, 1, 0, 1)]),
            [],
        )
        rows = wheel.field_comparison(
            [packet(2000, -1, 2), packet(12000, -2, 6, sequence=3, integer=-1)]
        )
        self.assertEqual([r["app_differs"] for r in rows if r["axis"] == "y"], [0, 1])
        events = [packet(i * 10000, -1, i * 2) for i in range(1, 16)]
        self.assertEqual([r["band"] for r in wheel.speed_windows(events, [], 0, 0.2)], ["slow"])

    def test_binary_evidence_requires_load_reference(self):
        self.assertFalse(inspector.literal_refs(["adrp x1, 0x1000", "ldr d3, [x2, #0x18]"]))
        self.assertEqual(
            inspector.literal_refs(["adrp x1, 14 ; 0x1000", "ldr d3, [x1, #0x18]"]), [(4120, "d")]
        )
        self.assertTrue(inspector.close([0.800000011920929], 0.8))
        self.assertFalse(inspector.close([0.8001], 0.8))

    def test_browser_page_cannot_move_the_strip(self):
        source = (ROOT / "physics/observe.html").read_text()
        self.assertNotRegex(
            source, r"\.scroll(?:To|By|IntoView)\(|\.scrollTop\s*=[^=]|dispatchEvent\(|preventDefault\("
        )
        self.assertIn("!e.isTrusted", source)
        self.assertIn("connect-src 'none'", source)
        self.assertNotRegex(source, r"<script[^>]+src=|fetch\(|localStorage|sendBeacon\(")

    @unittest.skipUnless(shutil.which("node"), "Optional browser analysis checks require Node")
    def test_tabular_math(self):
        source = (ROOT / "physics/observe.html").read_text()
        pure = re.search(r'<script id="analysis">(.*?)</script>', source, re.S)[1]
        subprocess.run(
            ["node", "--check"],
            input="\n".join(re.findall(r"<script[^>]*>(.*?)</script>", source, re.S)),
            text=True,
            check=True,
        )
        subprocess.run(
            ["node", "-"],
            input=pure
            + """
        const assert = require("node:assert/strict");
        const base={positions:[],wheels:[],scrolls:[],duration:600,flags:[],maxY:100};
        assert.equal(analyzeScroll(base).intervalP95,null);
        const data={...base,positions:[[0,21],[100,22],[206,23],[219,24],[230,22],[255,21]],
          wheels:[[100,0,1,0,22,0],[211,0,-1,0,23,0]]};
        const m=analyzeScroll(data);
        assert.equal(m.turns[0].lag,19);
        assert.equal(m.turns[0].oldDirection,1);
        assert.equal(m.stops.length,1);
        assert.equal(m.bands[0].band,"slow");
        data.wheels[1][4]=20;
        assert.equal(analyzeScroll(data).turns[0].state,"already_moving");
        """,
            text=True,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()
