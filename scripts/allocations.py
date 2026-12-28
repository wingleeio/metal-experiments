#!/usr/bin/env python3
"""Diagnostic only. Trace the lab's own callback stacks over 120 consecutive renders."""
from collections import Counter
import argparse, csv, hashlib, json, os, re, shutil, subprocess, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CASES={'classic':[],'helper':['--helper'],'lean':['--lean'],
       'metal4':['--metal4'],'lean4':['--metal4','--lean']}
FIRST=60
LAST=180
MARKERS=r'''
// Test-only markers, outside the measured region. Keep calls and symbols
// even in an optimized build. No application source file is modified.
static void *volatile markerStart, *volatile markerStop;
__attribute__((noinline,optnone)) static void heapWindowBegin(void) {
    markerStart = malloc(29);
}
__attribute__((noinline,optnone)) static void heapWindowEnd(void) {
    markerStop = malloc(43);
    static const char signal[] = "heap-window-closed\n";
    (void)write(2,signal,sizeof(signal)-1);
}
'''

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def build(temp, worker=False):
    # Isolate both the temporary markers and the resulting test binary.
    src=temp/'src'
    shutil.copytree(ROOT/'src',src,ignore=shutil.ignore_patterns('.dream'))
    shutil.copyfile(ROOT/'build.sh',temp/'build.sh')
    path=src/'main.m'
    text=path.read_text().replace('enum Driver {',MARKERS+'\nenum Driver {',1)
    anchor='''    double arrived = now();
    @autoreleasepool {
        [self render:update cad:nil at:arrived];
    }'''
    if worker:
        anchor='            [self render:nil cad:nil at:now()];'
    assert text.count(anchor)==1
    text=text.replace(anchor,f'''    if (count == {FIRST}) heapWindowBegin();
{anchor}
    if (count == {LAST}) heapWindowEnd();''')
    path.write_text(text)
    dream=Path(os.getenv('DREAM',ROOT.parent/'dream/target/fastrel/dream')).resolve()
    subprocess.run(['sh','build.sh'],cwd=temp,check=True,env=dict(os.environ,DREAM=str(dream)))
    return temp/'build/scroll',sha(path)

def allocation_site(line):
    # malloc_history -allEvents lists callers from root to leaf. Save only
    # symbols and the size. Drop process addresses and all unrelated stacks.
    frames=[re.sub(r'^0x[0-9a-fA-F]+ ','',s.strip()) for s in line.split(']: ',1)[1].split(' | ')]
    names=[i for i,x in enumerate(frames) if x.startswith('(scroll) ')]
    if not names: raise RuntimeError('could not symbolize the test application')
    pos=names[-1]
    owner=frames[pos][len('(scroll) '):]
    entry=frames[pos+1] if pos+1<len(frames) else 'unresolved'
    entry=re.sub(r'0x[0-9a-f]+','<address>',entry)
    size=int(re.search(r'\[size=(\d+)\]',line)[1])
    return owner,entry,size

def trace(exe,source_hash,case,folder,seconds,automatic, flags=None):
    out=folder/(case+'.csv')
    meta=folder/(case+'.json')
    if out.exists() or meta.exists(): raise RuntimeError('use a fresh output folder')
    work=exe.parent.parent
    events=work/'frames.csv'
    args=['--warmup','0.25','--seconds',str(seconds)]
    args+=(['--input','tape']+CASES[case]) if flags is None else flags
    owner='Lab fetched]' if 'demand' in args else 'Lab metalDisplayLink:needsUpdate:'
    env=dict(os.environ,MallocStackLoggingNoCompact='1',MallocStackLoggingDirectory=str(work))
    env.pop('MallocStackLogging',None)
    if automatic:
        env.pop('OBJC_DEBUG_POOL_ALLOCATION',None)
    else:
        # Only this profiling child. MallocStackLoggingNoCompact turns
        # on debug pool allocation automatically on the measured runtime.
        env['OBJC_DEBUG_POOL_ALLOCATION']='NO'
    child=subprocess.Popen([str(exe),'--csv',str(events),*args],cwd=work,env=env,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    for line in child.stderr:
        if line.strip()=='heap-window-closed':break
    else:
        raise RuntimeError('test ended before reaching the second marker')
    history=subprocess.Popen(['/usr/bin/malloc_history',str(child.pid),'-quiet','-noContent','-allEvents'],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,errors='replace')
    seen=0
    stack=Counter()
    frees=0
    for line in history.stdout:
        if line.startswith('FREE '):frees+=1
        if not line.startswith(('ALLOC ','VM_ALLOC ')):continue
        if 'heapWindowBegin' in line:
            assert seen==0
            seen=1
            continue
        if 'heapWindowEnd' in line:
            assert seen==1
            seen=2
            continue
        if seen!=1 or owner not in line:continue
        key=allocation_site(line)
        stack[(line.split(' ',1)[0],*key)]+=1
    errors=history.stderr.read()
    history.wait()
    stdout,stderr=child.communicate(timeout=45)
    if history.returncode or child.returncode or seen!=2 or not frees:
        raise RuntimeError((history.returncode,child.returncode,seen,frees,errors[:500],stderr[:500]))
    report=json.loads(stdout)
    with events.open() as f:
        frames=[r for r in csv.DictReader(f) if FIRST<=int(r['i'])<LAST]
    assert len(frames)==LAST-FIRST and all(int(r['code'])==0 and int(r['completed']) for r in frames)
    assert not report['occlusions'] and not report['errors']
    if flags is not None:
        assert all(int(r['event_flags']) & 1 for r in frames)
        assert sum(int(r['settling']) for r in frames)>=LAST-FIRST-2
    history.stdout.close()
    history.stderr.close()
    with out.open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['kind','innermost_lab_frame','next_external_frame','block_bytes','events'])
        for key,n in stack.most_common(): w.writerow([*key,n])
    count=sum(stack.values())
    total=sum(k[-1]*n for k,n in stack.items())
    meta.write_text(json.dumps(dict(test=case,arguments=args,begin=FIRST,end_exclusive=LAST,
        events=count,bytes=total,submissions=len(frames),csv_sha256=sha(out),source_sha256=source_hash,
        instrumented_binary_sha256=sha(exe)),sort_keys=True,indent=2)+'\n')
    print(case,len(frames),'submissions',count,'allocation records',total,'bytes',len(stack),'grouped sites',flush=True)

def main():
    if not __debug__: raise RuntimeError('Use Python without optimization')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder',type=Path,required=True)
    parser.add_argument('--cases',choices=CASES,nargs='+',default=list(CASES))
    parser.add_argument('--seconds',type=float,default=12.0)
    parser.add_argument('--automatic-pools',action='store_true',help='allow stack logging to enable pool debugging')
    args=parser.parse_args()
    args.folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='heap-',dir=ROOT/'build') as t:
        exe,source=build(Path(t))
        for case in args.cases:trace(exe,source,case,args.folder,args.seconds,args.automatic_pools)
if __name__=='__main__':main()
