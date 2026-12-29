"""Check evidence accounting independently of the duration of a Metal run."""

from collections import Counter
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "floor"))
import deltas
import intervals
import episodes
import feedback
import queue_memory
import stop_pixels
import report
import trajectory
import work

# Avoid shadowing lab/verify.py if that module has already been imported.
spec = importlib.util.spec_from_file_location("floor_verify", ROOT / "floor/verify.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def entry(i, time, source, visual, at, commit=1, flags=2):
    return dict(
        i=i,
        source_offset=source,
        visual_offset=visual,
        measured=1,
        commit=commit,
        shown=int(commit > 0),
        actual=at,
        sampled=time,
        input=time,
        target=time,
        event_flags=flags,
        settling=0,
        gpu_end=0,
        present_end=0,
        deadline=0,
        fetch=0,
        ready=0,
    )


class FloorTests(unittest.TestCase):
    def test_phase_loss_and_recovery_are_different(self):
        meta = dict(hz=120, label="ref", trial="ref-01")
        trace = [
            dict(
                measured=True,
                commit=1,
                shown=True,
                actual=actual / 120,
                target=t / 120,
                visual_offset=t * 10,
                gpu_end=(t - 2) / 120,
                present_end=(t - 2) / 120,
            )
            for t, actual in [(11, 0), (12, 12), (13, 14), (14, 0), (15, 15), (16, 0)]
        ]
        r = intervals.link_changes(meta, trace, dict(zero=3, step_errors=1), 1200)
        self.assertEqual((r["pairs"], r["even"], r["long"]), (2, 1, 1))
        self.assertEqual((r["upper_transition"], r["upper_ready_before_previous"]), (1, 1))
        self.assertEqual((r["lower_transition"], r["lower_one_zero"], r["lower_bad_step"]), (1, 1, 1))
        self.assertEqual((r["even_wrong"], r["wrong_duration"], r["zero_edge"]), (1, 2, 2))
        trace[2]["actual"] -= 0.4 / 120
        r = intervals.link_changes(meta, trace, dict(zero=3, step_errors=1), 1200)
        self.assertEqual(r["off_phase"], 2)

    def test_newest_available_positive_and_earlier_target(self):
        meta = dict(hz=120, label="map", trial="map-01")

        def frame(target, actual, handler, sample, measured=True):
            return dict(
                measured=measured,
                commit=1,
                shown=True,
                actual=actual / 120,
                target=target / 120,
                feedback=handler / 120,
                sampled=sample / 120,
            )

        # Handler for 1 arrives after 2, which is still the newest result at sample 4.8.
        trace = [
            frame(1, 1, 4.5, 0, False),
            frame(2, 3, 3.1, 0.5),
            frame(3, 0, 5, 2),
            frame(4, 4, 5, 3.2),
            frame(5, 5, 5.1, 4.8),
            frame(7, 7, 7.1, 6),
        ]
        scored = feedback.score(meta, trace, dict(lower_transition=1))
        late, gap, both = scored
        self.assertEqual((late["opportunities"], late["hits"], late["wrong_positive"]), (4, 1, 1))
        self.assertEqual((late["no_history"], late["wrong_zero"]), (1, 0))
        self.assertEqual((gap["flags"], gap["missed"], both["flags"]), (1, 1, 0))
        self.assertIsNone(
            next(row for row in feedback.summary(scored) if row["rule"] == "both")["precision_pct"]
        )
        # Keep earlier late feedback unavailable until after both samples.
        trace[1]["feedback"] = 5 / 120
        late = feedback.score(meta, trace, dict(lower_transition=1))[0]
        self.assertEqual((late["flags"], late["missed"]), (0, 1))
        with self.assertRaises(AssertionError):
            feedback.score(meta, trace, dict(lower_transition=2))
        self.assertEqual(feedback.summary([]), [])

    def test_lag_episode_pairs_and_delayed_feedback(self):
        meta = dict(hz=120, label="map", trial="map-01")

        def draw(t, shown, feedback):
            return dict(
                i=t,
                measured=1,
                commit=1,
                shown=1,
                target=t / 120,
                actual=shown / 120,
                feedback=feedback / 120,
                sampled=(t - 3) / 120,
                returned=(t - 2.9) / 120,
                present_end=(t - 2.8) / 120,
            )

        trace = [
            draw(10, 10, 10.1),
            draw(11, 12, 12.1),
            draw(12, 13, 13.1),
            draw(13, 0, 14.2),
            draw(14, 14, 14.1),
        ]
        phase = dict(one_late=2, upper_transition=1, lower_transition=1)
        spans, example = episodes.counts(meta, trace, phase)
        self.assertEqual(len(spans), 1)
        self.assertEqual(example, [])
        self.assertAlmostEqual(spans[0]["ms_to_return"], 1000 / 60)
        result = episodes.summary(spans)[-1]
        self.assertEqual(
            (result["paired"], result["zero_exits"], result["zero_after_return"]), (1, 1, 1)
        )
        self.assertEqual((result["preceding_known"], result["preceding_after_return"]), (0, 1))
        # Truncating the start changes eligibility. Out-of-order feedback must not leak into the past.
        truncated, _ = episodes.counts(meta, trace[1:], dict(phase, upper_transition=0))
        partial = episodes.summary(truncated)[-1]
        self.assertEqual((partial["edges"], partial["paired"], partial["exits"]), (1, 0, 1))
        self.assertIsNone(partial["median_ms"])
        partial, _ = episodes.counts(meta, trace[:-1], dict(phase, lower_transition=0))
        self.assertIsNone(partial[0]["first_zero_feedback_ms"])
        with self.assertRaises(AssertionError):
            episodes.counts(meta, trace[:3], phase)
        self.assertEqual(episodes.summary([]), [])

    def test_link_boundary_phase_and_step_failures_are_distinct(self):
        meta = dict(hz=120, start=0, end=0.05, label="ref", trial="ref-01")
        frames = [
            dict(
                measured=1,
                commit=1,
                shown=1,
                callback=(i + 0.25) / 120,
                deadline=(i + 1) / 120,
                target=(i + 3) / 120,
                actual=(i + 3) / 120,
            )
            for i in range(6)
        ]

        def grade(skip=0, step=0):
            return report.link_health(meta, frames[skip:], dict(positive=6 - skip, step_errors=step))

        self.assertEqual(grade()["matched"], 1)
        self.assertEqual(grade(1)["covered"], 0)
        self.assertEqual(grade(1)["edge_warning"], 1)
        self.assertEqual(grade(step=1)["covered"], 0)
        for t in frames:
            t["actual"] += 1 / 120
        self.assertEqual(grade()["covered"], 1)
        self.assertEqual(grade()["late"], 6)
        self.assertEqual(grade()["matched"], 0)
        frames[2]["actual"] = frames[1]["actual"]
        self.assertEqual(grade()["irregular_intervals"], 2)
        self.assertEqual(grade()["covered"], 0)

    def test_schedules_have_balanced_order_and_idle_brackets(self):
        for seq in (work.PAIRED, work.MATERIALS, work.LOOKUP, work.DIRECT):
            self.assertEqual(seq[::3], "I" * 13)
            pairs = Counter(seq[i : i + 2] for i in range(1, len(seq), 3))
            self.assertEqual(len(pairs), 2)
            self.assertEqual(pairs[seq[1:3]], 6)
            self.assertEqual(pairs[seq[1:3][::-1]], 6)
        self.assertEqual(work.NAMES[work.LOOKUP[2]], "lookup")
        self.assertEqual([work.NAMES[k] for k in work.DIRECT[1:3]], ["linear", "map"])

    def test_flat_crossover_controls_position_and_order(self):
        parts = work.FLAT.split("I")
        self.assertEqual((parts[0], parts[-1]), ("", ""))
        active = parts[1:-1]
        paths = set("STMP")
        self.assertEqual(len(active), 8)
        self.assertTrue(all(len(row) == 4 and set(row) == paths for row in active))
        for slot in zip(*active):
            self.assertEqual(Counter(slot), dict.fromkeys(paths, 2))
        adjacent = Counter((a, b) for row in active for a, b in zip(row, row[1:]))
        self.assertEqual(adjacent, {(a, b): 2 for a in paths for b in paths if a != b})

    def test_shared_gpu_estimate_charges_all_work_and_keeps_failed_reports(self):
        a = dict(
            round=1, label="A", positive=100, submits=100, seconds=2, gpu_mw=1000, evidence="drawable"
        )
        b = dict(a, label="B", positive=50, gpu_mw=750)
        data = {r["metric"]: r for r in deltas.visible([a, b], "A", "B")}
        self.assertEqual(data["gpu_mw"]["delta"], -250)
        self.assertEqual(data["gross_uj_per_positive"]["delta"], 10000)
        for change in ({"evidence": "model"}, {"gpu_mw": None}, {"positive": 0}):
            costs = deltas.visible([a, dict(b, **change)], "A", "B")
            self.assertNotIn("gross_uj_per_positive", {r["metric"] for r in costs})

    def test_paired_median_and_order_reversal(self):
        rows = [
            dict(round=1, path="A", gpu=10),
            dict(round=1, path="B", gpu=7),
            dict(round=2, path="B", gpu=8),
            dict(round=2, path="A", gpu=7),
            dict(round=3, path="A", gpu=20),
            dict(round=3, path="B", gpu=17),
        ]
        (r,) = deltas.paired(rows, "A", "B", "path", ["gpu"])
        self.assertEqual((r["pairs"], r["lower"], r["delta"]), (3, 2, -3))
        self.assertEqual((r["ref_first_delta"], r["ref_last_delta"]), (-3, 1))
        self.assertNotEqual(r["delta"], r["treatment"] - r["baseline"])
        with self.assertRaises(ValueError):
            deltas.paired(rows[:-1], "A", "B", "path", ["gpu"])

    def test_positive_unchanged_and_zero_with_motion(self):
        rows = [
            entry(0, 1.00, 0, 0, 0),
            entry(1, 1.01, 0, 0, 1.02),
            entry(2, 1.02, 0, 0, 0, flags=8),
            entry(3, 1.03, 1, 1, 0),
            entry(4, 1.04, 1, 1, 1.06),
        ]
        m = dict(hz=120, label="A", trial="A-01", zero=3)
        r = trajectory.classify(m, rows, "split")
        self.assertEqual((r["zero_changed"], r["zero_unchanged"], r["zero_unanchored"]), (1, 1, 1))
        self.assertEqual((r["zero_begin"], r["zero_other_direct"]), (1, 2))
        rows[2]["input"] += 0.001
        with self.assertRaisesRegex(ValueError, "dated after"):
            trajectory.classify(m, rows, "split")

    def test_wrap_coast_resets_on_contact(self):
        rows = [
            entry(0, 1.0, 3071, 3071, 1.01),
            entry(1, 1 + 1 / 120, 1, 3071.25, 1.02, flags=1),
            entry(2, 1 + 2 / 120, 3070, 3070, 1.03),
        ]
        rows[1]["settling"] = 1
        self.assertEqual(trajectory.check(rows, 120, "split"), 0)
        rows[-1]["visual_offset"] += 2 / trajectory.Q
        with self.assertRaises(ValueError):
            trajectory.check(rows, 120, "split")

    def test_long_gaps_with_without_drops_and_wrong_steps(self):
        rows = [
            entry(0, 1.00, 0, 0, 1.02),
            entry(1, 1.01, 1, 1, 0),
            entry(2, 1.02, 2, 2, 1.04),
            entry(3, 1.03, 2, 2, 0, commit=0),
            entry(4, 1.04, 3, 3, 1.06),
            entry(5, 1.045, 6, 6, 1.07),
        ]
        win = dict(
            positive=4,
            begin_s=0,
            leg=1,
            expected_step=1,
            irregular=2,
            bad_step=1,
            label="A",
            trial="A-01",
        )
        (r,) = intervals.classify(dict(epoch=1.0, hz=100), rows, [win])
        self.assertEqual((r["long"], r["gap_zero_between"], r["gap_no_zero"]), (2, 1, 1))
        self.assertEqual((r["gap_skip_between"], r["step_error_regular"]), (1, 1))
        self.assertEqual(r["regular_error_input_irregular"], 1)

    def test_early_work_needs_both_timestamps_and_distinguishes_intervening_attempts(self):
        a = entry(0, 1.00, 0, 0, 1.02)
        b = entry(1, 1.01, 1, 1, 1.04)
        c = entry(2, 1.02, 1, 1, 0)
        w = dict(
            positive=2,
            begin_s=0,
            leg=1,
            expected_step=1,
            irregular=1,
            bad_step=0,
            label="A",
            trial="A-01",
        )

        def count(*rows):
            (r,) = intervals.classify(dict(epoch=1, hz=100), rows, [w])
            return tuple(
                r["gap_" + key]
                for key in (
                    "both_before_previous",
                    "consecutive_early",
                    "regular_input_early",
                    "consecutive_with_margin",
                )
            )

        for gpu, call in [(0, 1.01), (1.01, 0), (1.01, 1.0291), (1.0291, 1.01)]:
            self.assertEqual(count(a, dict(b, gpu_end=gpu, present_end=call)), (0, 0, 0, 0))
        b.update(gpu_end=1.02, present_end=1.019)
        self.assertEqual(count(a, b), (1, 1, 1, 1))
        self.assertEqual(count(a, c, b), (1, 0, 0, 0))
        self.assertEqual(count(a, dict(b, input=1.02)), (1, 1, 0, 1))
        self.assertEqual(count(a, dict(b, gpu_end=1.028)), (0, 0, 0, 1))

    def test_feedback_anchor_and_duration_are_auditable(self):
        meta = dict(hz=120, trial="grid-01")
        first = dict(entry(0, 1, 0, 0, 1.0), callback=0.98, anchor=0, request=0)
        more = dict(
            entry(1, 1, 0, 0, 1 + 2 / 120), callback=1.001, anchor=1.0, request=1 + 2 / 120 - 0.00025
        )
        result = report.grid_requests(meta, [first, more])
        self.assertEqual((result["requested"], result["fallback"], result["within"]), (1, 1, 1))
        never = dict(more, actual=0)
        self.assertEqual(report.grid_requests(meta, [first, never])["requested_zero"], 1)
        for bad in [
            dict(more, anchor=1.0001),
            dict(more, request=1.015),
            dict(more, callback=1.1),
            dict(more, request=0),
        ]:
            with self.assertRaises(ValueError):
                report.grid_requests(meta, [first, bad])

    def test_pixel_gate_rejects_mismatch_or_excluded_shape(self):
        data = audit.records("lookup-m4")
        self.assertEqual(audit.pixels("lookup-m4"), 893971800)
        for changed in (data[:-1], [dict(data[0], mismatches=1), *data[1:]]):
            with patch.object(audit, "records", return_value=changed):
                with self.assertRaises(AssertionError):
                    audit.pixels("lookup-m4")

    def test_reject_changed_source_or_missing_path(self):
        a = {"src/main.m": "a", "src/other.h": "b"}
        audit.validate_manifest(a, dict(a, other="c"))
        for broken in ({"src/main.m": "a"}, {**a, "src/main.m": "b"}):
            with self.assertRaises(AssertionError):
                audit.validate_manifest(broken, a)

    def test_q16_stop_projection(self):
        self.assertEqual(stop_pixels.recover("3071.999999900"), 0)
        self.assertEqual(stop_pixels.recover("1.031250000"), 67584)
        with self.assertRaisesRegex(ValueError, "precision"):
            stop_pixels.recover("0.000007629")
        with self.assertRaisesRegex(ValueError, "position"):
            stop_pixels.recover("-1.2")
        with self.assertRaisesRegex(ValueError, "coverage"):
            stop_pixels.estimates(audit.DATA / "stops.csv", [0])
        audit.recorded_stops()

    def test_pair_context_by_api_and_stage(self):
        rows = audit.records("direct-context")
        result = queue_memory.summarize(rows)
        self.assertEqual(len(result), 30)
        self.assertEqual({r["pairs"] for r in result}, {4})
        self.assertEqual(
            {(r["reference"], r["candidate"]) for r in result}, {("linear", "map"), ("linear4", "map4")}
        )
        with self.assertRaisesRegex(ValueError, "complete"):
            queue_memory.summarize(rows[:-1])
        with self.assertRaisesRegex(ValueError, "complete"):
            queue_memory.summarize(rows[5:10] + rows[:5] + rows[10:])
        with self.assertRaisesRegex(ValueError, "Thermal"):
            queue_memory.summarize([dict(rows[0], thermal="2"), *rows[1:]])

    def test_missing_meter_data_is_not_zero_energy(self):
        self.assertEqual(work.states([dict(start=1, end=2)], 1, 2), {})
        with self.assertRaisesRegex(ValueError, "below"):
            work.power([dict(start=1, end=1.79)], 1, 2)


if __name__ == "__main__":
    unittest.main()
