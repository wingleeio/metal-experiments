from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'scripts'))
from analyze import analyze,intervals,measurements,quantile,summarize


def frame(i,code=0,zero=False,offset=None):
    time=10+i/120
    f=dict(callback=time,acquired=time+0.000001,deadline=time+0.008, target=time+0.025,
           offset=offset if offset is not None else i*50,code=code,measured=1,busy=0,generation=1,
           commit=0,completed=0,called=0,shown=0,status=0,actual=0)
    if code==0:
        f.update(input=time-0.002,content=time-0.004,decision=time+0.00001,begin=time+0.00002,
                 sampled=time+0.00003,encoded=time+0.00004,commit=time+0.00005,returned=time+0.00007,
                 present=time+0.00009,present_end=time+0.0001,gpu_start=time+0.0002,gpu_end=time+0.0006,
                 shown=1,completed=1,called=1,status=4,actual=0 if zero else time+0.025,
                 feedback=time+0.026,fetch=0,ready=0)
    return f

def meta(rows):
    return dict(args=[],hz=120,label='unit',trial='unit-01',start=10,end=11,epoch=9,cpu_pct=2,
                machine_busy_pct=50,windowserver_whole_run_pct=None,phys_end=500,phys_start=400,
                metal_end=128,content_resources=16,loop_wakes=0,retries=0,last_failed=0,caught_up=True,
                producer_skips=0,callbacks=len(rows),callbacks_total=len(rows),submitted=sum(bool(t['commit']) for t in rows),
                positive=sum(bool(t['actual']) for t in rows),zero=sum(t['shown'] and not t['actual'] for t in rows),
                unknown=sum(bool(t['commit'] and not t['shown']) for t in rows),overflow=0,errors=0,
                visible_start=1,visible_end=1,exit_status=0)

class TraceTests(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(quantile([4,1,3,2],0.5),2)
        self.assertEqual(quantile([4,1,3,2],0.99),4)
        self.assertIsNone(quantile([],0.95))
    def test_each_missed_opportunity_is_counted_once(self):
        trace=[frame(0),frame(2,code=2),frame(3,zero=True),frame(4)]
        r,s=analyze(meta(trace),trace)
        self.assertEqual(r['target_gaps'],1)
        self.assertEqual(r['guard_skips'],1)
        self.assertEqual(r['zero_despite_timely'],1)
        self.assertEqual(r['shown_gaps'],3)
        self.assertEqual(r['estimated_opportunities'],5)
        self.assertEqual(r['missed_update_pct'],60)
        self.assertEqual(s['step_error_px'],[])
        total=summarize([r],{'unit':s})[0]
        self.assertEqual(total['missed_update_pct'],60)
        self.assertEqual(total['clean_runs'],0)
    def test_repeated_position_and_content_clock(self):
        r=[frame(0,offset=3040),frame(1,offset=18),frame(2,offset=18)]
        m,s=analyze(meta(r),r)
        self.assertEqual(s['step_px'],[50,0])
        self.assertEqual(s['step_error_px'],[0,50])
        self.assertEqual(m['unchanged_steps'],1)
        self.assertAlmostEqual(m['input_to_shown_us_50'],27000)
        self.assertAlmostEqual(m['content_to_shown_us_50'],29000)
    def test_sparse_input_has_no_continuous_frame_rate_requirement(self):
        r=[frame(0),frame(30)]
        m=meta(r);m.update(args=['--input','pulse'],inputs=2)
        a,s=analyze(m,r)
        self.assertEqual(a['pulses_shown'],2)
        self.assertIsNone(a['target_gaps'])
        self.assertIsNone(a['missed_update_pct'])
        self.assertEqual(s['step_px'],[])
    def test_lean_is_unknown(self):
        r=[frame(0)]; r[0].update(actual=0,shown=0)
        m=meta(r);m.update(args=['--lean'])
        a,_=analyze(m,r)
        self.assertEqual(a['unknown'],1)
        self.assertIsNone(a['missed_update_pct'])
        self.assertIsNone(a['shown_hz'])
    def test_quantization_and_reversal(self):
        a=intervals([1,1.01,1.03,1.03,1.02],100)
        self.assertEqual((a['missing'],a['duplicate'],a['reversed']),(1,1,1))
    def test_bad_completion_fails_closed(self):
        r=[frame(0)];r[0]['completed']=0
        with self.assertRaises(AssertionError):
            analyze(meta(r),r)

    def test_gpu_stage_calibration_and_missing_data(self):
        from analyze import stage_measurements
        r=[dict(commit=1,vertex_begin=100,vertex_end=125,fragment_begin=140,fragment_end=200),
           dict(commit=1,vertex_begin=0,vertex_end=0,fragment_begin=0,fragment_end=0)]
        s=stage_measurements(r,0.5)
        self.assertEqual(s['vertex_us'],[12.5])
        self.assertEqual(s['stage_span_us'],[50])
        self.assertEqual(s['between_stages_us'],[7.5])

    def test_present_helper_preserves_feedback_but_hides_call_time(self):
        rows=[frame(0),frame(1,zero=True)]
        for r in rows:
            r.update(present=0,present_end=0,called=0)
        m=meta(rows); m['args']=['--helper']
        a,s=analyze(m,rows)
        self.assertEqual(a['missed_update_pct'],50)
        self.assertEqual(a['timed_present_calls'],0)
        self.assertEqual(s['critical_us'],[])
        self.assertEqual(len(s['gpu_us']),2)

    def test_layer_updates_do_not_count_as_presentations(self):
        rows=[frame(0,code=7)]
        rows[0].update(input=9.999,encoded=10.001)
        m=meta(rows);m.update(args=['--driver','layer','--input','tape'])
        a,s=analyze(m,rows)
        self.assertIsNone(a['shown_hz'])
        self.assertIsNone(a['missed_update_pct'])
        self.assertEqual(a['layer_updates'],1)
        self.assertEqual(a['submitted'],0)
        self.assertAlmostEqual(s['input_to_layer_commit_us'][0],2000)

    def test_idle_is_successful_only_if_last_input_was_shown(self):
        for zero in [True,False]:
            rows=[frame(0,zero=zero)]
            rows[0]['measured']=0
            m=meta([]);m.update(args=['--input','static'],callbacks_total=1)
            a,_=analyze(m,rows)
            self.assertEqual(a['submitted'],0)
            self.assertEqual(a['final_input_shown'],int(not zero))

    def test_retries_count_only_one_acknowledged_change(self):
        rows=[frame(0,zero=True),frame(1),frame(2)]
        for r in rows:r['input']=9.995
        m=meta(rows);m.update(args=['--input','pulse'],inputs=1)
        a,_=analyze(m,rows)
        self.assertEqual(a['pulses_submitted'],1)
        self.assertEqual(a['pulses_shown'],1)
        self.assertEqual(a['positive'],2)
        self.assertEqual(a['fresh_inputs_shown'],1)

    def test_busy_slots_and_regressing_scene_are_invalid(self):
        rows=[frame(0),frame(1)]
        rows[1]['busy']=2
        with self.assertRaises(AssertionError):analyze(meta(rows),rows)
        rows[1].update(busy=0,generation=0)
        with self.assertRaises(AssertionError):analyze(meta(rows),rows)

    def test_input_triggered_stream_has_no_display_callback_targets(self):
        rows=[frame(0),frame(1),frame(3)]
        for r in rows:r.update(target=0,deadline=0)
        m=meta(rows);m['args']=['--driver','demand','--input','tape']
        a,s=analyze(m,rows)
        self.assertIsNone(a['target_gaps'])
        self.assertIsNone(a['estimated_opportunities'])
        self.assertIsNone(a['missed_update_pct'])
        self.assertEqual(a['shown_gaps'],1)
        self.assertEqual(a['shown_hz'],3)
        self.assertEqual(a['adjacent_steps'],1)
        self.assertEqual(s['target_lead_us'],[])

class PacingTests(unittest.TestCase):
    def test_late_predecessor_and_wrapped_double_step(self):
        from pacing import summarize as pacing_summary
        a, b, c = frame(0, offset=3020), frame(1, zero=True), frame(2, offset=48)
        a['actual'] += 1/120
        a['feedback'] = a['actual'] + 0.001
        report = pacing_summary([([a, b, c], 120)])
        self.assertIn('Previous submission shown over half a period late: 1/1', report)
        self.assertIn('Previous feedback available at admission: 0/1', report)
        self.assertIn('Isolated zero bracketed by one reported interval: 1/1', report)
        self.assertIn('100 px', report)

    def test_process_boundaries_and_consecutive_drops(self):
        from pacing import summarize as pacing_summary
        runs = [([frame(0)], 120), ([frame(1, zero=True), frame(2)], 120),
                ([frame(3), frame(4, zero=True), frame(5, zero=True), frame(6)], 120)]
        report = pacing_summary(runs)
        self.assertIn('Zero-time drawable reports: 3', report)
        self.assertIn('Previous feedback available at admission: 0/2', report)
        self.assertIn('Isolated zero bracketed by one reported interval: 0/0', report)
        self.assertNotIn('Median displacement', report)

if __name__=='__main__': unittest.main()
