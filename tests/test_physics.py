"""Contract checks for the observers. None of these inputs count as measurements."""

import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lab"), str(ROOT / "physics")]
import inspect_scroll as inspector
import device_curves as curves
import wheel_fields as wheel


spec = importlib.util.spec_from_file_location("physics_audit", ROOT / "physics/audit.py")
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)


class CurveTests(unittest.TestCase):
    def test_bracketing_and_endpoints(self):
        lo, mid, hi = (dict(HIDAccelIndex=i) for i in [0, 8192, 32768])
        for index, result in [
            (-4, (lo, lo, 0.0)),
            (0, (lo, lo, 0.0)),
            (8192, (lo, mid, 1.0)),
            (20480, (mid, hi, 0.5)),
            (32768, (mid, hi, 1.0)),
            (65536, (hi, hi, 0.0)),
        ]:
            self.assertEqual(curves.pair([lo, mid, hi], index), result)
        for records in ([], [hi, lo], [mid, mid]):
            with self.assertRaises(ValueError):
                curves.pair(records, 0)

    def test_no_comparison_when_registry_values_are_ambiguous_or_absent(self):
        point = lambda k: {"HIDParameters": {"HIDScrollAcceleration": k}}
        for choices in ([], [point(1), point(2)]):
            with patch.object(curves, "registry", side_effect=[choices, []]):
                result = curves.compare([])
                self.assertFalse(result["comparison_available"])
                self.assertEqual(result["unique_results"], [])

    def test_layer_route_identity_and_incomplete_route(self):
        for generation, version in [("26", "26.4"), ("27", "27.0.1")]:
            browser = evidence.read(version + ".json")
            report = evidence.read("layers-" + generation + ".json")
            self.assertEqual(evidence.verify_layers(report, browser), 14)
            with self.assertRaisesRegex(ValueError, "layer image"):
                evidence.verify_layers(dict(report, uuids={"WebCore": ""}), browser)
            del report["checks"]["frame_wheel_and_placement_entries"]
            with self.assertRaisesRegex(ValueError, "layer stages"):
                evidence.verify_layers(report, browser)

    def test_point_image_identity_and_missing_fields(self):
        for generation, version in [("26", "26.4"), ("27", "27.0.1")]:
            browser = evidence.read(version + ".json")
            report = evidence.read("points-" + generation + ".json")
            self.assertEqual(evidence.verify_points(report, browser), 9)
            with self.assertRaisesRegex(ValueError, "AppKit identity"):
                evidence.verify_points(dict(report, uuids={**report["uuids"], "AppKit": "x"}), browser)
            report["checks"]["wheel_double_points_reach_integer_getter"] = False
            with self.assertRaisesRegex(ValueError, "signatures"):
                evidence.verify_points(report, browser)

    def test_method_addresses_require_contiguous_code(self):
        start = {}
        self.assertEqual(
            inspector.parse_methods("a:\n0x10 first\n0x14 next", start), {"a": ["first", "next"]}
        )
        self.assertEqual(start, {"a": 16})
        with self.assertRaisesRegex(ValueError, "Non-contiguous"):
            inspector.parse_methods("a:\n0x10 first\n0x18 next", {})

    def test_actual_inspection_and_mutation(self):
        a, b, c = (evidence.read(file) for file in ("26.4.json", "testing-156.json", "curve.json"))
        self.assertEqual(evidence.verify(a, b, c), (62, 43, 11))
        c["unique_results"][0]["setting_q16"] -= 1
        with self.assertRaisesRegex(ValueError, "midpoint"):
            evidence.verify(a, b, c)
        c = evidence.read("curve.json")
        a["safari"]["fallback_curve"]["GainLinear"] += 1 / 65536
        with self.assertRaisesRegex(ValueError, "coefficients"):
            evidence.verify(a, b, c)
        b["chrome"]["checks"].popitem()
        with self.assertRaisesRegex(ValueError, "signatures"):
            evidence.verify(evidence.read("26.4.json"), b, c)

    def test_merge_checks_must_cover_decision_and_output(self):
        for key in ("chrome", "safari"):
            a = evidence.read("26.4.json")
            checks = a[key]["checks"]
            del checks[next(k for k in checks if k.startswith("merge_"))]
            checks["merge_unrelated"] = True
            with self.assertRaisesRegex(ValueError, "queue merge"):
                evidence.verify(a, evidence.read("testing-156.json"), evidence.read("curve.json"))

    def test_second_safari_requires_native_branch_and_edge_values(self):
        a, b, c = [evidence.read(file) for file in ("26.4.json", "27.0.1.json", "curve-27.json")]
        self.assertEqual(evidence.verify_second(a, b, c), 70)
        b["safari"]["checks"]["native_event_source_zero"] = False
        with self.assertRaisesRegex(ValueError, "signatures"):
            evidence.verify_second(a, b, c)
        b = evidence.read("27.0.1.json")
        b["safari"]["edge_coefficients"]["Trackpad"] = 0.55
        with self.assertRaisesRegex(ValueError, "edge coefficients"):
            evidence.verify_second(a, b, c)
        b = evidence.read("27.0.1.json")
        del b["safari"]["checks"]["alternate_requires_one"]
        with self.assertRaisesRegex(ValueError, "specific Safari"):
            evidence.verify_second(a, b, c)
        c["unique_results"][0]["derived"][0] = 0
        with self.assertRaisesRegex(ValueError, "recomputed"):
            evidence.verify_second(a, evidence.read("27.0.1.json"), c)

    def test_coefficient_reader_rejects_mismatched_export(self):
        import apple_stubs as stubs
        import struct

        label = stubs.COEFFICIENT + "Trackpad"
        named = {
            "ScrollingEffectsController16handleWheelEvent": [
                "adrp x9, 5 ; 0x5000",
                "ldr x9, [x9, #0x28] ; " + label,
            ]
        }
        with patch.object(stubs, "read", side_effect=[123, struct.pack("<d", 0.075)]) as read:
            self.assertEqual(
                stubs.referenced_coefficients([], {123: label}, named), {"Trackpad": 0.075}
            )
            self.assertEqual(read.call_args_list[0].args[1], 0x5028)
        with patch.object(stubs, "read", return_value=123):
            with self.assertRaisesRegex(ValueError, "reference"):
                stubs.referenced_coefficients([], {123: stubs.COEFFICIENT + "Touch"}, named)
        self.assertEqual(stubs.referenced_coefficients([], {}, {"other": []}), {})

    def test_manifest_is_limited_to_reviewed_release_roots(self):
        data = evidence.read("sources.json")
        self.assertEqual(evidence.sources(data), 60)
        for key in ["file:///untrusted", evidence.BASES[1] + "../other", evidence.BASES[0] + "/tmp"]:
            with self.assertRaises(ValueError):
                bad = dict(data)
                del bad[next(k for k in data if k.startswith(evidence.BASES[0]))]
                evidence.sources({**bad, key: "1" * 64}, folder=None)


def packet(us, delta, offset, phase=4, momentum=0, sequence=1, integer=None):
    return dict(
        delivery_us=us,
        event_us=us - 100,
        phase=phase,
        momentum=momentum,
        offset_q16=offset * 65536,
        scale=2,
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
    def test_sparse_delivery_while_already_at_rest(self):
        events = [packet(1000, -1, 2, 0, 4), packet(70000, -1, 4, 0, 4), packet(100000, -1, 6, 0, 4)]
        frames = [
            dict(report(events[i], at, 2 + i * 2), settling=0) for i, at in ((0, 20000), (2, 110000))
        ]

        def measure():
            return wheel.coast_gaps(events, list(wheel.indexed_submissions(events, frames, 0)), 0)

        (row,) = measure()
        self.assertEqual(
            (row["kind"], row["gap_ms"], row["before_change_ms"], row["after_change_ms"]),
            ("new_after_rest", 90, 50, 40),
        )
        self.assertEqual(row["change_packet"], 2)
        frames[0]["settling"] = 1
        self.assertEqual(measure()[0]["kind"], "pending")
        frames[0]["settling"] = 0
        frames[0]["actual"] = 0.080
        self.assertEqual(measure()[0]["kind"], "already_due")
        events[1]["momentum"] = 8
        self.assertFalse(measure())
        events[1]["momentum"] = 1
        self.assertFalse(measure())

    def test_direct_travel_separates_commit_and_report(self):
        # Validate accounting with hand-written numeric records only.
        events = [packet(1000, 0, 0, 1), packet(2000, 1, 3070), packet(3000, -1, 0)]
        a = report(events[0], 4000, 0)
        b = report(events[1], 0, 3070)
        c = report(events[2], 12000, 0)
        b["shown"] = 0
        for frames, pre, post in [([a, c], 4, 0), ([a, b, c], 0, 4)]:
            (row,), excluded = wheel.turn_travel(events, frames, 0)
            self.assertFalse(excluded)
            self.assertEqual((row["input_path_px"], row["returned_to_start"]), (4, 1))
            self.assertEqual((row["before_submission_px"], row["after_submission_px"]), (pre, post))
        b.update(shown=1, actual=0.009)
        rows, excluded = wheel.turn_travel(events, [a, b, c], 0)
        self.assertEqual(len(rows), 2)
        self.assertEqual(sum(x["mixed"] for x in rows), 0)

    def test_direct_travel_rejects_ambiguous_or_cross_phase_samples(self):
        a, m, b = packet(1000, 0, 2, 1), packet(2000, -1, 4), packet(3000, 1, 2)
        left, right = report(a, 3500, 2), report(b, 7000, 2)
        self.assertEqual(wheel.turn_travel([a, m, b, b], [left, right], 0), ([], {"ambiguous": 1}))
        self.assertEqual(wheel.turn_travel([a, m, b], [right, left], 0), ([], {"report_order": 1}))
        self.assertEqual(
            wheel.turn_travel([a, m, b], [left, dict(right, visual_offset=2.5)], 0),
            ([], {"target_mismatch": 1}),
        )
        for altered in (dict(m, phase=1), dict(m, phase=32), dict(m, momentum=4), dict(m, precise=0)):
            self.assertEqual(wheel.turn_travel([a, altered, b], [left, right], 0), ([], {}))

    def test_direct_travel_partitions_partial_cancellation(self):
        # Five packets. One out-and-back section collapsed before commit,
        # another submitted without a positive report, one pixel net.
        points = [0, 2, 0, 3, 1]
        events = [
            packet((i + 1) * 1000, (points[i - 1] - x) / 2 if i else 0, x) for i, x in enumerate(points)
        ]
        frames = [report(events[i], t, points[i]) for i, t in [(0, 4000), (3, 0), (4, 12000)]]
        frames[1]["shown"] = 0
        (row,), _ = wheel.turn_travel(events, frames, 0)
        self.assertEqual(
            [row[k] for k in ("input_path_px", "submitted_path_px", "reported_path_px")], [9, 5, 1]
        )
        self.assertEqual((row["before_submission_px"], row["after_submission_px"]), (4, 4))

    def test_recontact_without_turn_needs_postcontact_evidence(self):
        m = packet(20000, -1, 2, 0, 4)
        start = packet(30000, 0, 2, 32)
        b = packet(40000, 0, 2, 1)
        events = [m, start, b]
        frames = [
            report(m, 28000, 0.5),
            report(m, 35000, 1),
            report(start, 39000, 1.75),
            report(b, 52000, 2),
        ]
        shown = wheel.index_reports(events, frames, 0)
        (r,) = wheel.zero_contacts(events, shown, 200000)
        self.assertEqual(
            (r["observed"], r["began_packet"], r["old_queued_px"], r["continued_px"]), (1, 3, 0.5, 1)
        )
        (r,) = wheel.zero_contacts(events, shown, 38000)
        self.assertEqual((r["observed"], r["began_packet"]), (0, None))
        self.assertEqual(wheel.zero_contacts([m, packet(190000, 0, 2, 1)], shown, 300000), [])
        self.assertEqual(wheel.zero_contacts([m, packet(30000, 1, 0, 1)], shown, 200000), [])

    def test_quiet_end_distinguishes_spacing_and_steps_across_wrap(self):
        events = [packet(1000, -1, 3070, 0, 1), packet(30000, -1, 0, 0, 4), packet(41000, 0, 0, 0, 8)]
        frames = [
            report(events[0], 18000, 3070),
            report(events[1], 30000, 3071.25),
            report(events[2], 64000, 0),
        ]
        shown = wheel.index_reports(events, frames, 0)
        (r,) = wheel.ends(events, shown, 400000)
        self.assertEqual((r["observed"], r["reverse"], r["over_one"], r["exact"]), (1, 0, 1, 1))
        self.assertAlmostEqual(r["max_gap_ms"], 34)
        self.assertAlmostEqual(r["max_step_px"], 1.25)
        self.assertAlmostEqual(r["last_move_ms"], 34)
        (r,) = wheel.ends(events, shown, 65000)
        self.assertEqual((r["observed"], r["status"]), (0, "truncated"))
        (r,) = wheel.ends(events + [packet(90000, 0, 0, 1)], shown, 400000)
        self.assertEqual((r["observed"], r["status"]), (0, "next_event"))
        (r,) = wheel.ends(events, shown[:-1], 400000)
        self.assertEqual((r["exact"], r["residual_px"]), (0, None))
        (r,) = wheel.ends(events[-1:], [], 400000)
        self.assertEqual(r["status"], "no_vertical_motion")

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

    def test_fixed_fields_are_independent(self):
        old = packet(1000, 1, 0)
        a = dict(packet(2000, 0, 0), fixed_y=-0.25)
        b = dict(packet(3000, -2, 0), fixed_y=1)
        self.assertEqual(wheel.fixed_fields([old], "y")["fixed_samples"], 0)
        self.assertEqual(
            wheel.fixed_fields([old, a, b], "y"),
            dict(fixed_samples=2, fixed_nonzero=2, fixed_fractional=1, fixed_while_point_zero=1),
        )

    def test_matched_point_groups_exclude_other_counts_phases_and_field_disagreements(self):
        def observed(t, direction, app, count=3, momentum=0):
            return dict(
                packet(t, app, 0, sequence=count, integer=direction, momentum=momentum),
                double_y=direction,
            )

        events = [
            observed(1, -1, -2),
            observed(2, +1, 1),
            observed(3, -1, -2),
            observed(4, -1, -1.04, 4),
            observed(5, 1, 1.04, 4),
            observed(6, 1, 1, momentum=4),
            observed(7, -1, -1, 2),
            dict(observed(8, -1, -2, momentum=4), double_y=-0.5),
            dict(observed(9, -1, -2, momentum=4), has_cg=0),
        ]
        rows = wheel.signed_point_groups(events)
        self.assertEqual(len(rows), 3)
        self.assertIsNone(rows[0]["signed_sum"])
        self.assertEqual(rows[1]["negative_count"], 2)
        self.assertEqual(rows[1]["positive_count"], 1)
        self.assertEqual([r["signed_sum"] for r in rows[1:]], [-1.0, 0.0])

    def test_point_compatibility_requires_different_candidates(self):
        events = [
            packet(1000, 1, 0),
            packet(2000, -2, 0, sequence=3, integer=-1),
            packet(3000, -1, 0, sequence=3, integer=-1),
            dict(packet(4000, -1.03, 0, sequence=3, integer=-1), double_y=-1),
        ]
        self.assertEqual(
            wheel.point_paths(events, "y"),
            dict(
                compatible_both=1,
                compatible_double_only=1,
                compatible_integer_only=1,
                compatible_neither=1,
            ),
        )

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
        assert.equal(analyzeScroll(base).increments.fractionalScaled,null);
        const both={...base,passive:true,
          positions:[[8,10,8,0],[16,10,16,2],[24,12,24,3]],
          wheels:[[8,0,3,0,10,0],[8,0,-3,0,10,0],[16,0,2,0,10,0]]};
        assert.deepEqual(analyzeScroll(both).betweenSamples.map(s=>[s.both,s.net,s.sampledStep]),
          [[true,0,0],[false,2,2]]);
        assert.deepEqual(analyzeScroll({...both,passive:false}).betweenSamples,[]);
        for (const [idx,v] of [[3,1],[4,0],[5,1]]) {
          const wheels=both.wheels.map(w=>w.slice());wheels[0][idx]=v;
          assert.equal(analyzeScroll({...both,wheels}).betweenSamples.length,1);
        }
        const fine={...base,scale:2,positions:[[0,0],[10,1],[15,1],[20,1.5],[35,1.75],[60,2.75],[70,2.25],[80,100]]};
        assert.deepEqual(analyzeScroll(fine).increments,
          {count:4, fractionalCss:3, fractionalScaled:1, smallestCss:.25});
        const zoom={...base,scale:1.5,positions:[[10,10],[20,11],[70,13],[100,14]]};
        assert.equal(analyzeScroll(zoom).bands[0].increments.fractionalScaled,1);
        assert.equal(analyzeScroll(zoom).increments.fractionalCss,0);
        const data={...base,positions:[[0,21],[100,22],[206,23],[219,24],[230,22],[255,21]],
          wheels:[[100,0,1,0,22,0],[211,0,-1,0,23,0]]};
        const m=analyzeScroll(data);
        assert.equal(m.turns[0].lag,19);
        assert.equal(m.turns[0].oldDirection,1);
        assert.equal(m.stops.length,1);
        assert.equal(m.bands[0].band,"slow");
        assert.equal(m.stops[0].shorter,null);
        const final={...base,positions:[[130,11],[160,12],[182,12],[201,12],[216,13],[258,14]]};
        const [stop]=analyzeScroll(final).stops;
        assert.deepEqual(stop.stillSamples,[2,0]);
        assert.equal(stop.shorter,1);
        assert.equal(stop.increments.count,3);
        data.wheels[1][4]=20;
        assert.equal(analyzeScroll(data).turns[0].state,"already_moving");
        """,
            text=True,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()
