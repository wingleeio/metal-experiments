#!/usr/bin/env python3
"""Sample macOS footprint on isolated lab children. No timing conclusions."""
import argparse
import hashlib
import json
import shlex
import subprocess
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPTIONS={
    'classic':'--driver split',
    'metal4':'--driver split --metal4',
    'clear':'--driver split --mode clear',
    'baked':'--driver split --mode baked',
    'large':'--driver split --width 3024 --height 1964',
    'oneShot':'--driver demand --input static --retry-final',
    'onChange':'--driver demand --input pulse --retry-final',
    'layerTape':'--driver layer --input tape',
    'animation':'--driver ca',
}
def run(exe,label,path):
    times=[2.,6.,10.,15.,22.] if label in ('oneShot','animation') else [3.5]
    args=shlex.split(OPTIONS[label])+['--warmup','1','--seconds',str(times[-1]+2.5)]
    meta=path/(label+'.json')
    if meta.exists() or list(path.glob(label+'-*.txt')):
        raise RuntimeError('choose an empty output location for '+label)
    started=time.monotonic()
    child=subprocess.Popen([str(exe)]+args,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    measurements=[]
    for t in times:
        try:
            child.wait(timeout=max(0,started+t-time.monotonic()))
            raise RuntimeError('lab closed before profile '+str(child.communicate()))
        except subprocess.TimeoutExpired:
            at=time.monotonic()-started
            snapshot=subprocess.run(['/usr/bin/footprint','-p',str(child.pid),'-f','bytes'],
                capture_output=True,text=True,timeout=20)
        if snapshot.returncode:
            child.communicate(timeout=40)
            raise RuntimeError((snapshot.stderr,snapshot.stdout[:200]))
        dest=path/(label+'-%g.txt'%t)
        dest.write_text(snapshot.stdout)
        measurements.append(dict(elapsed=at,file=dest.name,sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
    stdout,stderr=child.communicate(timeout=40)
    if child.returncode: raise RuntimeError((stderr,child.returncode))
    result=json.loads(stdout)
    result['binary_sha256']=hashlib.sha256(exe.read_bytes()).hexdigest()
    result['args']=args
    result['snapshots']=measurements
    meta.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(label,round(result['phys_end']/2**20,1),'MiB process,',
          round(result['metal_end']/2**20,1),'MiB device',flush=True)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder',type=Path,required=True)
    parser.add_argument('--cases',choices=OPTIONS,nargs='+',default=list(OPTIONS))
    args=parser.parse_args()
    args.folder.mkdir(parents=True,exist_ok=True)
    for label in args.cases:
        run(ROOT/'build/scroll',label,args.folder)
if __name__=='__main__':main()
