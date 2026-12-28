#!/usr/bin/env python3
"""Collect only our delegate and acquisition worker subtrees with macOS sample."""
import argparse
import hashlib
import json
import re
import subprocess as sp
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CASES={'legacy':['--driver','legacy'],'classic':[], 'metal4':['--metal4'], 'ahead':['--driver','ahead']}

def extract(raw):
    rows=[]
    depth=None
    for line in raw.split('Call graph:\n',1)[1].split('Total number in stack',1)[0].splitlines():
        m=re.match(r'^(\D*?)(\d+) (.+)$',line)
        if not m:continue
        rank=len(m[1])
        symbol=m[3].split('  (in ',1)[0].strip()
        if depth is not None and rank<=depth:depth=None
        if depth is None:
            if symbol in ('-[Lab tick:]','-[Lab metalDisplayLink:needsUpdate:]'):role='delegate'
            elif '-[Lab beginFetching]' in symbol:role='worker'
            else:continue
            depth=rank
        symbol=re.sub(r'0x[0-9a-fA-F]+','<address>',symbol)
        rows.append([role,(rank-depth)//2,int(m[2]),symbol])
    if not rows:raise RuntimeError('no active callbacks in sample')
    return rows

def count(rows):
    totals={}
    for role,depth,n,fn in rows:
        if role not in totals:totals[role]=dict(samples=0,next_drawable=0,semaphore_trap=0)
        t=totals[role]
        if depth==0:t['samples']+=n
        if fn=='-[CAMetalLayer nextDrawable]':t['next_drawable']+=n
        if fn in ('semaphore_timedwait_trap','semaphore_wait_trap'):t['semaphore_trap']+=n
    return totals

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder',type=Path,required=True)
    p.add_argument('--cases',choices=CASES,nargs='+',default=list(CASES))
    o=p.parse_args()
    o.folder.mkdir(exist_ok=True,parents=True)
    exe=ROOT/'build/scroll'
    for label in o.cases:
        dest=o.folder/(label+'.json')
        if dest.exists():raise RuntimeError('choose a fresh directory')
        args=['--seconds','7','--warmup','1','--input','tape']+CASES[label]
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/'stacks.txt'
            with sp.Popen([str(exe),*args],stdout=sp.PIPE,stderr=sp.PIPE,text=True) as child:
                try:child.wait(timeout=1.35)
                except sp.TimeoutExpired:
                    sp.run(['/usr/bin/sample',str(child.pid),'5','1','-mayDie','-file',str(file)],
                           capture_output=True,check=True,timeout=40)
                out,err=child.communicate(timeout=30)
                if child.returncode: raise RuntimeError(err[:400])
                result=json.loads(out)
                assert result['submitted'] and not result['errors'] and not result['occlusions']
            rows=extract(file.read_text())
        totals=count(rows)
        report=dict(binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),args=args,
            duration_s=5,interval_ms=1,totals=totals,columns=['role','depth','samples','symbol'],rows=rows)
        dest.write_text(json.dumps(report,indent=1)+'\n')
        print(label,totals,flush=True)
if __name__=='__main__':main()
