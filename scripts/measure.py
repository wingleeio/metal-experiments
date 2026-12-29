#!/usr/bin/env python3
"""Run an alternating, uncaptured matrix. Requires only the Python standard library."""
import argparse
import datetime
import gzip
import hashlib
import json
from pathlib import Path
import platform
import random
import shlex
import shutil
import subprocess as sp
import time

ROOT = Path(__file__).resolve().parents[1]
PAIRS = {
    'paths': {
        'retained': '', 'rebuild': '--mode rebuild', 'baked': '--mode baked', 'clear': '--mode clear',
        'metal4': '--metal4', 'lean3': '--lean', 'lean4': '--metal4 --lean',
    },
    'input': {
        'split1': '--input tape', 'split2': '--input tape --latency 2',
        'split4': '--input tape --metal4', 'ahead3': '--input tape --driver ahead', 'ahead4': '--input tape --driver ahead --metal4',
        'legacy': '--input tape --driver legacy', 'cap1': '--input tape --cap 1',
        'drawables2': '--input tape --drawables 2', 'split60': '--input tape --hz 60',
        'large4': '--input tape --metal4 --width 3024 --height 1964',
    },
    'stages': {
        'stageRetained':'--counters',
        'stageBaked':'--counters --mode baked',
        'stageClear':'--counters --mode clear',
        'stageLarge':'--counters --width 3024 --height 1964',
    },
    'handoff': {
        'cam':'--metal4 --input tape',
        'ahead':'--driver ahead --metal4 --input tape',
        'ticket':'--driver ticket --metal4 --input tape',
        'ticket3':'--driver ticket --input tape',
        'ticket2buf':'--driver ticket --metal4 --input tape --drawables 2',
    },
    'motion': {
        'clock4':'--metal4',
        'latest97':'--input tape --tape-hz 97 --metal4',
        'smooth97':'--input tape --tape-hz 97 --delay-ms 11 --metal4',
        'lead97':'--input tape --tape-hz 97 --delay-ms 8 --lead-ms 3 --metal4',
        'latest240':'--input tape --tape-hz 240 --metal4',
        'smooth240':'--input tape --tape-hz 240 --delay-ms 4.5 --metal4',
        'lead240':'--input tape --tape-hz 240 --delay-ms 2.5 --lead-ms 2 --metal4',
    },
    'stalls': {
        f'{driver}{duration}': f'--driver {driver} --document {producer} --stall {duration}'
        for duration in (0,5,10,20,50) for driver,producer in [('main','main'),('split','worker')]
    },
    'faults': {
        'inputMain50':'--input tape --document main --stall 50',
        'inputWorker50':'--input tape --document worker --stall 50',
        'inputInline50':'--input tape --driver main --document main --stall 50',
        'guard8':'--guard --late-us 8050 --late-every 8',
        'observe8':'--late-us 8050 --late-every 8',
        'guard5':'--guard --late-us 5000 --late-every 8',
        'guard4':'--guard --late-us 8050 --late-every 8 --metal4',
        'observe4':'--late-us 8050 --late-every 8 --metal4',
    },
    'pulses': {
        'immediate': '--input pulse --early-pause',
        'confirm': '--input pulse',
        'immediate4':'--input pulse --early-pause --metal4',
        'confirm4':'--input pulse --metal4',
        'onDemand':'--input pulse --driver demand',
        'onDemand4':'--input pulse --driver demand --metal4',
        'legacyPulse':'--input pulse --driver legacy --early-pause',
    },
    'verify_pulse': {
        'demandRetry':'--driver demand --input pulse --retry-final',
        'demandRetry4':'--driver demand --input pulse --retry-final --metal4',
        'demandPlain':'--driver demand --input pulse',
        'demandPlain4':'--driver demand --input pulse --metal4',
    },
    'latency': {
        'pref1':'--input tape',
        'pref2':'--input tape --latency 2',
        'pref4':'--input tape --metal4',
        'helper':'--input tape --helper',
        'ready3':'--input tape --driver ahead',
    },
    'stream': {
        'demand3':'--driver demand --input tape',
        'demand2':'--driver demand --input tape --drawables 2',
        'demandM4':'--driver demand --input tape --metal4',
        'demandM4pair':'--driver demand --input tape --metal4 --drawables 2',
        'demand120':'--driver demand --input tape --tape-hz 120',
        'cam120':'--input tape --tape-hz 120',
        'cam240':'--input tape',
    },
    'soak': {
        'classic':'--input tape --document worker --stall 50',
        'modern':'--input tape --document worker --stall 50 --metal4',
    },
    'idle': {
        'idle':'--input static --driver demand --retry-final',
        'paused':'--input static', 'active':'', 'active4':'--metal4',
        'ca':'--driver ca', 'activeBaked':'--mode baked',
        'layerTape':'--driver layer --input tape', 'metalTape':'--metal4 --input tape',
    },
}
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def get(*args):
    try:
        return sp.check_output(args, text=True, stderr=sp.DEVNULL, timeout=8).strip()
    except (sp.SubprocessError, FileNotFoundError):
        return None

def ws_time():
    # ps exposes aggregate CPU time in hundredths of a second. Never inspect window contents.
    pid=get("pgrep","-x","WindowServer")
    value=get("ps","-p",pid,"-o","time=") if pid and pid.isdigit() else None
    if not value: return None
    try:
        total=0
        for part in value.split(":"):
            total=60*total+float(part)
        return total
    except ValueError:
        return None

def one(exe, folder, label, args, iteration, duration, warmup, suite):
    key=f"{label}-{iteration:02}"
    log=folder/(key+'.json')
    if log.exists():
        raise SystemExit(f"{log} exists. Choose a fresh output directory.")
    temp=folder/(key+'.csv')
    switches=['--seconds',str(duration),'--warmup',str(warmup),*shlex.split(args)]
    command=[str(exe),'--csv',str(temp),*switches]
    old=ws_time()
    before=time.monotonic()
    date=datetime.datetime.now(datetime.timezone.utc).isoformat()
    result=sp.run(command,text=True,stdout=sp.PIPE,timeout=warmup+duration+40)
    elapsed=time.monotonic()-before
    new=ws_time()
    if not result.stdout.strip():
        raise RuntimeError(f"no result for {label}, exit {result.returncode}")
    m=json.loads(result.stdout)
    m.update(trial=key, label=label, iteration=iteration, suite=suite, args=switches, wall_s=elapsed, utc=date,
        exit_status=result.returncode, windowserver_whole_run_pct=(None if None in (old,new) else 100*(new-old)/elapsed))
    zipped=folder/(key+'.csv.gz')
    with temp.open('rb') as source,gzip.open(zipped,'wb',compresslevel=4) as sink:
        shutil.copyfileobj(source,sink)
    temp.unlink()
    m['trace_sha256']=sha(zipped)
    log.write_text(json.dumps(m,indent=2,sort_keys=True)+'\n')
    print(f"{key:20s} busy {m['machine_busy_pct']:5.1f}% CPU {m['cpu_pct']:5.2f}% {m['callbacks']} calls {m['submitted']} submits {m['positive']} positive {m['zero']} zero, {m['unknown']} unknown, exit {m['exit_status']}",flush=True)
    if result.returncode:
        raise SystemExit(f'{key} failed. Inspect the raw data and display visibility.')

def main(run_trial=one, *, executable=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite",choices=PAIRS)
    p.add_argument("--folder",type=Path,required=True)
    p.add_argument("--rounds",type=int,default=3)
    p.add_argument("--seconds",type=float,default=9)
    p.add_argument("--warmup",type=float,default=1.5)
    p.add_argument("--only",nargs='+')
    p.add_argument("--resume",action="store_true",help="reuse completed valid trials with matching binaries and settings")
    p.add_argument("--seed",type=int,default=90241)
    opts=p.parse_args()
    folder=opts.folder.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    if any(folder.iterdir()) and not opts.resume: p.error("use an empty folder or --resume")
    exe=executable or ROOT/'build/scroll'
    if opts.rounds<1: p.error("need at least one round")
    rng=random.Random(opts.seed)
    labels=list(opts.only or PAIRS[opts.suite])
    if not set(labels).issubset(PAIRS[opts.suite]): p.error("bad label for this suite")
    schedule=[]
    for i in range(opts.rounds):
        if i%2==0: rng.shuffle(labels)
        else: labels.reverse()
        schedule.append(labels[:])
    details={'macos':platform.mac_ver()[0], 'build':get("sw_vers","-buildVersion"),
             'chip':get('sysctl','-n','machdep.cpu.brand_string'),'cpus':get('sysctl','-n','hw.ncpu'),
             'sdk':get('xcrun','--sdk','macosx','--show-sdk-version'),
             'source_sha256':{str(x.relative_to(ROOT)):sha(x) for x in sorted((ROOT/'src').glob('*')) if x.is_file()},
             'executable':sha(exe),'shaders':sha(exe.with_name('scroll.metallib')),
             'seed':opts.seed,'schedule':schedule,'suite':opts.suite}
    env=folder/'environment.json'
    if opts.resume:
        if json.loads(env.read_text())!=details: p.error("environment or schedule changed")
    else:
        env.write_text(json.dumps(details,indent=2)+'\n')
    for i,row in enumerate(schedule,1):
        for label in row:
            if sha(exe)!=details['executable'] or sha(exe.with_name('scroll.metallib'))!=details['shaders']:
                raise RuntimeError("test binary changed during the suite")
            if opts.resume:
                key=f"{label}-{i:02}"
                prior=folder/(key+'.json')
                if prior.exists():
                    m=json.loads(prior.read_text())
                    want=['--seconds',str(opts.seconds),'--warmup',str(opts.warmup),*shlex.split(PAIRS[opts.suite][label])]
                    if (m['args']!=want or m['trial']!=key or m['exit_status'] or
                        m['trace_sha256']!=sha(folder/(key+'.csv.gz'))):
                        p.error(f"{prior} is incomplete or invalid. Keep the rejected trial separate.")
                    continue
            run_trial(exe, folder, label, PAIRS[opts.suite][label], i, opts.seconds,opts.warmup,opts.suite)
if __name__=='__main__': main()
