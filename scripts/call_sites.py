#!/usr/bin/env python3
"""List direct allocation and wait calls in our own arm64 binary. This is a static audit."""
from pathlib import Path
import argparse
import re
import subprocess

def audit(exe):
    asm=subprocess.check_output(['xcrun','otool','-arch','arm64','-tvV',str(exe)],text=True)
    functions={}
    owner=''
    for line in asm.splitlines():
        if line.endswith(':') and not line[0].isdigit():
            owner=line[:-1]
            functions[owner]=[]
        elif owner:
            functions[owner].append(line)
    def instructions(name):
        if name not in functions: raise ValueError(f"Missing {name} in the disassembly")
        return '\n'.join(functions[name])
    link=instructions('-[Lab runLink]')
    enter=link.index('scroll_rows')
    assert enter<link.index('addToRunLoop') and enter<link.index('beginFetching')
    row=next(k for k in functions if k.endswith('scroll_rows'))
    assert 'TPIDRRO_EL0' in instructions(row) and 'called.first' in instructions(row)
    print('runLink calls scroll_rows before acquisition and display registration.')
    print('scroll_rows includes a thread-local lookup and a first-call path.')
    hot={
        '-[Lab render:cad:at:]', '-[Lab consume:update:]',
        '-[Lab sampleOffset:tailState:]', '-[Lab presentSurface:trace:]', '-[Lab inputAt:offset:]',
        '-[Lab fetched]', '-[Lab signalFetched]', '-[Lab requestDrawable]', '-[Lab slotReturned]',
        '-[Lab metalDisplayLink:needsUpdate:]', '-[Lab tick:]',
        '-[Renderer encode:into:offset:scene:generation:slot:mode:]',
        '-[MetalFour encode:offset:scene:slot:]', '-[MetalFour submit:trace:]',
    }
    operations = "encode encode4 rows sample admit lookup lookup4 compute batches batches4".split()
    for op in operations:
        paths = [k for k in functions if k in ('_scroll_'+op, 'export.scroll_'+op)]
        if not paths:
            raise RuntimeError(f"Missing Dream operation {op}")
        hot.update(paths)
    print("Checked Dream operations", ", ".join(operations))
    for name in sorted(hot): instructions(name)
    symbols=('malloc','calloc','realloc','mmap','objc_alloc','objc_alloc_init','free','pthread_mutex_lock',
             'dispatch_semaphore_wait','os_unfair_lock_lock','usleep')
    pattern=re.compile(r'symbol stub for: _('+'|'.join(symbols)+r')$')
    hits=[]
    for name,lines in functions.items():
        for line in lines:
            match=pattern.search(line)
            if match: hits.append((name,match.group(1)))
    if not hits: raise RuntimeError('Unable to resolve imports in disassembly')
    print('Direct calls to checked C entry points in the complete binary')
    for item in sorted(set(hits)):
        name,symbol=item
        print(f'{hits.count(item):2}  {symbol:28}  {name}')
        if name in hot and (name,symbol)!=('-[Lab render:cad:at:]','usleep'):
            raise RuntimeError(f"Unexpected direct call from {name}")
    print('The display sleep is reachable only with a positive --late-us fault injection.')
    print('The blocking nextDrawable control and Objective-C calls require source review.')
    print('Indirect calls, runtime slow paths, framework and driver behavior require separate profiling.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe',type=Path,nargs='?',default=Path('build/scroll'))
    audit(parser.parse_args().exe)
