#!/usr/bin/env python3
"""Audit each trace and compute rates from raw events. No third party packages."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import csv
import gzip
import hashlib
import json
import math
import statistics as st

def quantile(xs, p):
    """Nearest-rank quantile, no interpolation across refresh intervals."""
    return sorted(xs)[max(0,math.ceil(len(xs)*p)-1)] if xs else None

def pct(n,d):
    return n*100/d if d else None

def intervals(times,hz):
    # Only for a requested fixed cadence, never for sparse input or an unknown VRR interval.
    gaps=[(b-a)*hz for a,b in zip(times,times[1:])]
    slots=[math.floor(g+0.5) for g in gaps]
    return dict(missing=sum(max(0,n-1) for n in slots), duplicate=sum(n==0 for n in slots),
                reversed=sum(x<0 for x in gaps), max_ms=max(gaps,default=0)*1000/hz,
                irregular=sum(abs(x-n)>0.2 for x,n in zip(gaps,slots)))

def arg(args,flag,default):
    return args[args.index(flag)+1] if flag in args else default

def diff(rows,a,b):
    return [(r[b]-r[a])*1e6 for r in rows if r[a]>0 and r[b]>0]

def positive(rows):
    return [r for r in rows if r['shown'] and r['actual']>0]

def measurements(rows,speed,hz):
    calls=[r for r in rows if r['commit']]
    good=[r for r in calls if r['completed'] and r['status']==4 and r['gpu_end']>=r['gpu_start']>0]
    f=positive(calls)
    # Use all attempts, including those with a zero presented time, for costs.
    samples={
        'record_us':diff(calls,'callback','returned'),
        'draw_us':diff(calls,'sampled','encoded'),
        'present_us':diff(calls,'callback','present'),
        'through_present_us':diff(calls,'callback','present_end'),
        'critical_us':[(max(r['present_end'],r['returned'])-r['callback'])*1e6
                       for r in calls if r['called']],
        'from_decision_us':diff(calls,'decision','present_end'),
        'gpu_us':diff(good,'gpu_start','gpu_end'),
        'to_gpu_us':diff(good,'commit','gpu_start'),
        'joint_us':diff(good,'callback','gpu_end'),
        'cpu_left_us':diff(rows,'callback','deadline'),
        'cpu_spare_us':diff(calls,'present','deadline'),
        'gpu_spare_us':diff(good,'gpu_end','target'),
        'target_lead_us':diff(calls,'callback','target'),
        'callback_to_shown_us':diff(f,'callback','actual'),
        'target_error_us':diff(f,'target','actual'),
        'input_to_shown_us':diff(f,'input','actual'),
        'input_age_us':diff(calls,'input','sampled'),
        'content_to_shown_us':[(r['actual']-r.get('content',r['input']))*1e6 for r in f
                               if r.get('content',r['input'])>0],
        'input_to_content_us':[(r.get('content',r['input'])-r['input'])*1e6 for r in f if r['input']>0],
        'sample_to_shown_us':diff(f,'sampled','actual'),
        'acquire_us':diff(rows,'callback','acquired'),
        'fetch_us':diff(calls,'fetch','ready'),
        'begin_us':diff(calls,'decision','begin'),
        'feedback_us':diff(f,'actual','feedback'),
        'shown_interval_us':[(b['actual']-a['actual'])*1e6 for a,b in zip(f,f[1:])],
    }
    # Quantify visible spatial jitter independently of cadence. Evaluate step
    # only on adjacent refreshes, using signed modular displacement.
    step=[(b['offset']-a['offset']+1536)%3072-1536
          for a,b in zip(f,f[1:]) if abs((b['actual']-a['actual'])*hz-1)<0.2]
    samples['step_px']=step
    samples['step_error_px']=[abs(x-speed/hz) for x in step]
    return samples

def stage_measurements(rows,us_per_tick):
    # A missing or unsupported boundary does not count as zero work.
    def pairs(a,b):
        return [(r[b]-r[a])*us_per_tick for r in rows if r['commit'] and 0 < r[a] <= r[b]]
    return {'vertex_us':pairs('vertex_begin','vertex_end'),
            'fragment_us':pairs('fragment_begin','fragment_end'),
            'stage_span_us':pairs('vertex_begin','fragment_end'),
            'between_stages_us':pairs('vertex_end','fragment_begin')}

def analyze(m,trace):
    args=m['args']
    hz=m['hz']
    speed=float(arg(args,'--speed',6000))
    driver=arg(args,'--driver','split')
    motion=arg(args,'--input','clock')
    continuous=motion in ('tape','clock') and driver not in ('ca','layer')
    paced=continuous and driver!='demand'
    lean='--lean' in args
    rows=[t for t in trace if t['measured']]
    calls=[t for t in rows if t['commit']]
    f=positive(calls)
    zeros=[t for t in calls if t['shown'] and t['actual']==0]
    unknown=[t for t in calls if not t['shown']]
    codes=Counter(int(t['code']) for t in rows)
    assert (len(rows),len(calls),len(f),len(zeros),len(unknown))==tuple(
        m[k] for k in ('callbacks','submitted','positive','zero','unknown'))
    assert codes[0]==len(calls) and len(trace)==m['callbacks_total']
    assert not m['overflow'] and not m['errors']
    assert m['visible_start'] and m['visible_end'] and not m['exit_status']
    if driver=='surface':
        # The drawable shows the column submitted with the CA transaction.
        # A GPU completion only exists for the one-time paint, never this loop.
        assert m['edge_width']==1 and m['ca_image_bytes']>=m['width']*4*3074
        assert all(not (t['completed'] or t['status'] or t['gpu_start'] or t['gpu_end']) for t in calls)
        assert all(t['called'] and t['encoded']<=t['present']<=t['present_end']<=t['commit'] for t in calls)
    else:
        assert all(t['completed'] and t['status']==4 for t in calls)
    assert all(t['busy'] < int(arg(args,'--cap',2)) for t in calls)
    assert all(0<=t['offset']<3072 for t in calls)
    assert all(a['generation']<=b['generation'] for a,b in zip(calls,calls[1:]))
    assert all(t['callback']<=t['sampled']<=t['encoded']<=t['commit']<=t['returned'] for t in calls)
    assert not unknown or lean
    assert all(t['called'] for t in calls) or lean or '--helper' in args
    assert not lean or len(unknown)==len(calls)
    assert sum(codes.values())==len(rows) and set(codes).issubset(set(range(8)))
    assert not codes[7] or driver=='layer'
    assert not m.get('occlusions',0)
    if driver=='layer':
        assert codes[7]>0 and not calls
    if driver=='ca':
        assert not calls and not rows
    elapsed=m['end']-m['start']
    targets=intervals([t['target'] for t in rows],hz)
    shown=intervals([t['actual'] for t in f],hz)
    timed=[t for t in calls if t['deadline']>0 and t['called']]
    available=len(rows)+targets['missing'] if paced else None
    late=[t for t in timed if t['present']>=t['deadline']]
    after_guard=[b for a,b in zip(rows,rows[1:]) if a['code']==2 and b['commit']]
    start=positive(trace)
    # Distinct pulse IDs are timestamps strictly after the initial paint's
    # sentinel. Include warm-up here because the process counts all inputs.
    def pulse_ids(part):
        return {t['input'] for t in part if t['commit'] and t['input']>m['epoch']+0.000002}
    skip_count=sum(codes[i] for i in (1,2,3,4,6))
    assert not continuous or len(calls)+skip_count==len(rows)
    metrics=dict(label=m['label'],trial=m['trial'],mode=motion,driver=driver,
         wall_seconds=elapsed, cpu_pct=m['cpu_pct'],busy_pct=m['machine_busy_pct'],
         ws_pct=m['windowserver_whole_run_pct'],phys_mib=m['phys_end']/2**20,
         start_mib=m['phys_start']/2**20,metal_mib=m['metal_end']/2**20,
         ca_image_mib=m.get('ca_image_bytes',0)/2**20,
         ca_start=m.get('ca_start') if driver=='ca' else None, ca_end=m.get('ca_end') if driver=='ca' else None,
         thermal_state=m.get('thermal_state'),
         resources_kib=m['content_resources']/1024,loop_wakes=m['loop_wakes'] if motion in ('pulse','static') else None,
         retries=m['retries'],final_failures=m['last_failed'],producer_skips=m['producer_skips'],
         pulses_received=m['inputs'] if motion=='pulse' else None,
         pulses_submitted=len(pulse_ids(trace)) if motion=='pulse' else None,
         pulses_shown=len(pulse_ids(start)) if motion=='pulse' else None,
         callbacks=len(rows),submitted=len(calls),positive=len(f),zero=len(zeros),unknown=len(unknown),
         first_shown_ms=1000*(start[0]['actual']-m['epoch']) if start else None,
         final_input_shown=int(m['caught_up'] and bool(start) and start[-1]['input']==next((t['input'] for t in reversed(trace) if t['commit']),None))
              if motion in ('static','pulse') else None,
         generations=len(set(t['generation'] for t in calls)),
         slots_skipped=codes[1],guard_skips=codes[2],drawable_skips=codes[3],clean_skips=codes[5],
         other_skips=codes[4]+codes[6],max_busy=max((r['busy'] for r in rows),default=0),
         late_callbacks=sum(t['deadline']>0 and t['callback']>=t['deadline'] for t in rows),
         timed_present_calls=len(timed),late_present_calls=len(late),
         late_calls_shown=len(positive(late)),after_guard_calls=len(after_guard),
         after_guard_zero=sum(t['shown'] and not t['actual'] for t in after_guard),
         layer_updates=codes[7] if driver=='layer' else None,
         layer_hz=codes[7]/elapsed if driver=='layer' else None,
         gpu_after_target=sum(t['gpu_end']>=t['target'] for t in timed),
         zero_despite_timely=sum(t['called'] and 0<t['present']<t['deadline'] and 0<t['gpu_end']<t['target'] for t in zeros),
         shown_late_half_period=sum(t['actual']-t['target']>0.5/hz for t in f if t['deadline']>0),
         fresh_inputs_shown=len(set(t['input'] for t in f if t['input'])),
         simulated_grid_hz=hz if continuous else None,
         offered_hz=len(rows)/elapsed if driver!='ca' else None,
         shown_hz=len(f)/elapsed if not lean and driver not in ('ca','layer') else None,
         app_cpu_us_per_submission=m['cpu_pct']*1e4*elapsed/len(calls) if calls else None,
         app_cpu_us_per_positive=m['cpu_pct']*1e4*elapsed/len(f) if f else None,
         missed_given_target_slots=available-len(f) if available and not lean else None,
         target_gap_pct=pct(targets['missing'],available),
         skipped_count=skip_count,
         presented_unique_times=len({r['actual'] for r in f}) if f else None,
         zero_pct=pct(len(zeros),len(calls)) if not lean else None,
         estimated_opportunities=available,deadline_samples=sum(r['deadline']>0 for r in rows),
         target_gaps=targets['missing'] if paced else None,
         target_duplicates=targets['duplicate'] if paced else None,
         target_irregular=targets['irregular'] if paced else None,
         shown_gaps=shown['missing'] if continuous and f else None,
         shown_duplicates=shown['duplicate'] if continuous and f else None,
         reversed_shows=shown['reversed'] if continuous and f else None,
         irregular_shows=shown['irregular'] if continuous and f else None,
         worst_gap_ms=shown['max_ms'] if continuous and f else None,
         missed_update_pct=pct(available-len(f),available) if available and not lean else None)
    if driver=='surface':
        metrics['gpu_after_target']=metrics['zero_despite_timely']=None
    samples=measurements(rows,speed,hz)
    if driver=='layer':
        changes=[t for t in rows if t['code']==7]
        samples['layer_cpu_us']=diff(changes,'callback','encoded')
        samples['input_to_layer_commit_us']=diff(changes,'input','encoded')
    if '--counters' in args:
        assert m['gpu_tick_us']>0
        samples.update(stage_measurements(calls,m['gpu_tick_us']))
    metrics['paired_stage_samples']=len(samples.get('stage_span_us',[])) if '--counters' in args else None
    if not continuous:
        for k in ('step_px','step_error_px','shown_interval_us'): samples[k]=[]
    metrics['unchanged_steps']=sum(x==0 for x in samples['step_px'])
    metrics['adjacent_steps']=len(samples['step_px'])
    for k,x in samples.items():
        for p in (1,50,95,99,100):
            metrics[k+'_'+str(p)]=quantile(x,p/100)
    return metrics,samples

def summarize(data, samples):
    by=defaultdict(list)
    for run in data: by[run['label']].append(run)
    sums=[]
    for label,group in sorted(by.items()):
        def total(key):
            return sum(r[key] for r in group) if all(r[key] is not None for r in group) else None
        s={'label':label,'runs':len(group)}
        for k in ['callbacks','submitted','positive','zero','unknown','target_gaps','estimated_opportunities','guard_skips',
                  'drawable_skips','slots_skipped','other_skips','clean_skips','shown_gaps','shown_duplicates','target_duplicates',
                  'reversed_shows','irregular_shows','target_irregular','loop_wakes','late_callbacks','late_present_calls',
                  'gpu_after_target','zero_despite_timely','timed_present_calls','shown_late_half_period','adjacent_steps',
                  'layer_updates','late_calls_shown','after_guard_calls','after_guard_zero',
                  'paired_stage_samples','skipped_count','pulses_received','pulses_submitted','pulses_shown','missed_given_target_slots',
                  'unchanged_steps','final_failures','final_input_shown','producer_skips','retries','fresh_inputs_shown']:
            s[k]=total(k)
        for k in ['wall_seconds','cpu_pct','busy_pct','ws_pct','phys_mib','metal_mib','resources_kib','offered_hz','shown_hz',
                  'missed_update_pct','zero_pct','worst_gap_ms','first_shown_ms','max_busy','ca_image_mib',
                  'thermal_state','layer_hz','app_cpu_us_per_submission','app_cpu_us_per_positive','target_gap_pct']:
            xs=[r[k] for r in group if r[k] is not None]
            if xs:
                s[k+'_median']=st.median(xs); s[k+'_min']=min(xs); s[k+'_max']=max(xs)
        for k,x in samples[label].items():
            for p in (1,50,95,99,100):
                s[k+'_'+str(p)]=quantile(x,p/100)
        n=s['estimated_opportunities']
        if n:
            s['target_gap_pct']=pct(s['target_gaps'],n)
            s['offered_hz']=s['callbacks']/total('wall_seconds')
        if n and not s['unknown']:
            assert s['target_gaps']+s['skipped_count']+s['zero']==n-s['positive']
            s['shown_hz']=s['positive']/total('wall_seconds')
            s['missed_update_pct']=pct(n-s['positive'],n)
            s['clean_runs']=sum(r['missed_update_pct']==0 and r['shown_gaps']==0 and
                       r['shown_duplicates']==0 and not r['reversed_shows'] and not r['irregular_shows'] for r in group)
        if group[0]['mode']=='tape' and group[0]['driver']=='demand':
            s['shown_hz']=s['positive']/total('wall_seconds')
        if not s['unknown']: s['zero_pct']=pct(s['zero'],s['submitted'])
        s['unchanged_step_pct']=pct(s['unchanged_steps'],s['adjacent_steps'])
        sums.append(s)
    return sums

def write_table(file,rows):
    names=list(dict.fromkeys(k for x in rows for k in x))
    with file.open('w',newline='') as out:
        w=csv.DictWriter(out,fieldnames=names)
        w.writeheader()
        for r in rows: w.writerow({k:round(v,6) if type(v)==float else v for k,v in r.items()})

def process(path,write=True,run_sink=None):
    if not __debug__: raise RuntimeError('This audit requires Python assertions enabled')
    plan=json.loads((path/'environment.json').read_text())
    expected={f'{label}-{i:02}' for i,row in enumerate(plan['schedule'],1) for label in row}
    metrics=[]
    samples=defaultdict(lambda:defaultdict(list))
    for log in sorted(path.glob('*-*.json')):
        m=json.loads(log.read_text())
        assert m['trial']==log.stem and m['trial'] in expected and m['suite']==plan['suite']
        assert m['trial']==f"{m['label']}-{m['iteration']:02}"
        zipped=log.with_suffix('.csv.gz')
        if m['trace_sha256']!=hashlib.sha256(zipped.read_bytes()).hexdigest(): raise ValueError(str(zipped))
        with gzip.open(zipped,'rt') as f:
            trace=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
        result,s=analyze(m,trace)
        metrics.append(result)
        for k,v in s.items(): samples[m['label']][k]+=v
    if not metrics: raise ValueError('No runs in '+str(path))
    summary=summarize(metrics,samples)
    if run_sink is not None: run_sink.extend(metrics)
    if write:
        if {r['trial'] for r in metrics}!=expected: raise ValueError(f'Incomplete suite in {path}')
        write_table(path/'runs.csv',metrics)
        write_table(path/'summary.csv',summary)
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,nargs='+')
    p.add_argument('--check',action='store_true')
    opts=p.parse_args()
    for folder in opts.folder:
        for r in process(folder,not opts.check):
            def num(k):
                x=r.get(k)
                return '-' if x is None else f'{x:.3f}'
            print(f"{r['label']:16} {r['runs']} runs {r['positive']}/{r['submitted']} positive | gaps {r['target_gaps']} | missed {num('missed_update_pct')}% | CPU {num('cpu_pct_median')}% | to present P99 {num('present_us_99')} us | GPU P99 {num('gpu_us_99')} us | input p50 {num('input_to_shown_us_50')} us")
