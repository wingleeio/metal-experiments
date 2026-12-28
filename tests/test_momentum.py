from pathlib import Path
import csv
import gzip
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
import fixture
import gesture
import view
import mixed
import wake
import continuous
import finish


class MomentumTests(unittest.TestCase):
    def test_separate_fixture(self):
        source = ROOT / "lab/fixtures/mixed.csv"
        self.assertEqual(fixture.fixture(), source.read_text())
        packets = gesture.packets(source)
        self.assertEqual(len(packets), 217)
        windows = list(gesture.windows(packets))
        self.assertEqual(len(windows), 4)
        self.assertTrue(all(t0 >= 2000000 and t0 < t1 for t0, t1, _, _ in windows))

    def test_unchanged_leads(self):
        streams = []
        for case in fixture.CUES:
            f = ROOT / f"lab/fixtures/{case}.csv"
            self.assertEqual(f.read_text(), fixture.files()[f.name])
            rows = gesture.packets(f)
            changes = [b[:3] for a, b in zip([(0, 0, 0, 0)] + rows, rows) if a[2] != b[2]]
            streams.append(changes)
            self.assertEqual(len(list(wake.starts(rows))), 4)
        self.assertTrue(all(s == streams[0] for s in streams))

    def test_first_changed_report(self):
        events = [(2090000, 2090000, 0, 2), (2110000, 2110000, 0, 10), (2120000, 2120000, 6 * 65536, 2)]
        self.assertEqual(list(wake.starts(events)), [(2090000, 2110000, 2120000, 0)])
        self.assertEqual(
            list(wake.starts([(2000000, 2000000, 0, 7), (2120000, 2120000, 6 * 65536, 10)])),
            [(2120000, 2120000, 2120000, 0)],
        )

    def test_sustained_source(self):
        path = ROOT / "lab/fixtures/continuous.csv"
        self.assertEqual(fixture.long_flicks(), path.read_text())
        events = gesture.packets(path)
        self.assertEqual(len(events), 1129)
        starts = list(wake.starts(events))
        self.assertEqual(len(starts), 5)
        self.assertEqual(len(list(gesture.windows(events))), 4)
        self.assertTrue(all(a[0] < b[0] and a[1] < b[1] for a, b in zip(events, events[1:])))
        self.assertEqual(starts[3][2], 9275000)
        meta = dict(epoch=1.0, hz=120, inputs=len(events), trial="test", label="test")
        empty = continuous.sustained(meta, [], events)
        self.assertEqual(sum(r["shortfall"] for r in empty), 384)
        self.assertFalse(any(r["clean"] for r in empty))
        rows = [
            dict(
                actual=3.526 + i / 120,
                visual_offset=10 * i,
                measured=1,
                commit=1,
                shown=1,
                event_flags=2,
            )
            for i in range(96)
        ]
        perfect = continuous.sustained(meta, rows, events)[0]
        self.assertTrue(perfect["clean"])
        rows[55]["actual"] = 0
        missed = continuous.sustained(meta, rows, events)[0]
        self.assertFalse(missed["clean"])
        self.assertEqual((missed["bad_step"], missed["shortfall"], missed["irregular"]), (1, 1, 1))
        rows[55]["actual"] = 3.526 + 55 / 120
        rows[55]["visual_offset"] = 540
        frozen = continuous.sustained(meta, rows, events)[0]
        self.assertFalse(frozen["clean"])
        self.assertEqual((frozen["bad_step"], frozen["shortfall"], frozen["repeated"]), (2, 0, 1))

    def test_spacing_and_settled_distance(self):
        events = [
            (2000000, 2000000, 0, 2),
            (2500000, 2500000, 2 << 16, 3),
            (2600000, 2600000, 4 << 16, 7),
        ]

        def position(i, t, y):
            return dict(
                i=i,
                sampled=t,
                actual=t + 0.02,
                input=min(t, 2.6),
                event_flags=2 if i == 0 else 3 if i == 1 else 7,
                measured=1,
                shown=1,
                commit=1,
                visual_offset=y,
            )

        frames = [
            position(i, t, y)
            for i, (t, y) in enumerate(
                [(2.1, 0), (2.5, 2), (2.6, 3.75), (2.61, 3.4), (2.62, 3.8), (2.63, 4)]
            )
        ]
        row = finish.tail(dict(epoch=0, hz=100, trial="test", label="test"), frames, events)[0]
        self.assertAlmostEqual(row["quarter_ms"], 40)
        self.assertAlmostEqual(row["half_ms"], 40)
        self.assertAlmostEqual(row["pixel_unit_ms"], 50)
        self.assertEqual(row["interrupted_intervals"], 2)
        frames[-1]["actual"] = 0
        self.assertIsNone(
            finish.tail(dict(epoch=0, hz=100, trial="test", label="test"), frames, events)[0][
                "pixel_unit_ms"
            ]
        )

    def test_interruptions(self):
        # Retouch before settling and an absent momentum end both disqualify a stop.
        events = [
            (2500000, 2499999, 0, 2),
            (2600000, 2599999, 2 << 16, 3),
            (2620000, 2619999, 4 << 16, 7),
        ]
        self.assertEqual(len(list(gesture.windows(events))), 1)
        self.assertEqual(list(gesture.windows(events + [(2680000, 2679999, 6 << 16, 10)])), [])
        self.assertEqual(list(gesture.windows(events[:-1])), [])

    def test_corrupt_packets(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "motion.csv"
            for bad in (
                "0,-1,0,2",
                "40,20,0,16",
                "0,10000,0,0",
                "50,40,201326592,7",
                "20,junk,1,2",
                "50,40,2,3\n10,5,2,3",
            ):
                p.write_text("delivery_us,event_us,offset_q16,flags\n" + bad + "\n")
                with self.assertRaises(ValueError):
                    gesture.packets(p)

    def test_real_frame_order_and_embedded_html(self):
        p = ROOT / "lab/data/flick/trim-01.json"
        data = view.read_trial(p)
        shown = [r for r in data["frames"] if r["s"] == "shown"]
        self.assertEqual(len(shown), data["positive"])
        self.assertTrue(any(r["s"] == "zero" for r in data["frames"]))
        self.assertTrue(
            all(r["dy"] is None and r["y"] is None for r in data["frames"] if r["s"] != "shown")
        )
        with tempfile.TemporaryDirectory() as tmp:
            m = json.loads(p.read_text())
            m["trial"] = "</script><img src=x>"
            log = Path(tmp) / "test.json"
            log.write_text(json.dumps(m))
            z = log.with_suffix(".csv.gz")
            z.write_bytes(p.with_suffix(".csv.gz").read_bytes())
            out = Path(tmp) / "output.html"
            view.build([log], out)
            self.assertNotIn(m["trial"], out.read_text())
            self.assertIn(r"\u003c/script>", out.read_text())
            z.write_bytes(z.read_bytes() + b"!")
            with self.assertRaises(ValueError):
                view.read_trial(log)

    def test_omitting_feedback_cannot_score_a_stop(self):
        p = ROOT / "lab/data/mixed/linear-01.json"
        meta = json.loads(p.read_text())
        with gzip.open(p.with_suffix(".csv.gz"), "rt") as src:
            trace = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(src)]
        events = gesture.packets(ROOT / "lab/fixtures/mixed.csv")
        summary, legs = mixed.score_run(meta, trace, events)
        self.assertEqual(summary["direct_changed"], 0)
        self.assertEqual(len(legs), 4)
        for r in trace:
            if int(r["event_flags"]) & 4:
                r["shown"] = 0
                r["actual"] = 0
        summary, _ = mixed.score_run(meta, trace, events)
        self.assertEqual(summary["exact"], 0)
        self.assertGreater(summary["unknown"], 0)
        next(r for r in trace if r["commit"] and r["measured"])["source_offset"] += 0.25
        with self.assertRaises(ValueError):
            mixed.score_run(meta, trace, events)


if __name__ == "__main__":
    unittest.main()
