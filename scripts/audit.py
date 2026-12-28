#!/usr/bin/env python3
"""Recompute every published summary and verify trace and source hashes."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from analyze import process,write_table
from memory_summary import summarize_memory
from stacks import count as count_stacks
from pacing import report as pacing_report

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'results'
OLD={
    'stream':'stream-sources.tar.gz',
    'paths':'base-sources.tar.gz','motion':'base-sources.tar.gz',
    'interrupted-input':'base-sources.tar.gz',
    **{suite:'scoped-sources.tar.gz' for suite in ('stages','verify_pulse','idle','latency','soak')},
    **{suite:'measurement-sources.tar.gz' for suite in ('input','faults','pulses','handoff')},
}

def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def match_sources(suite,meta):
    if suite=='stalls':
        # The initial driver only recorded hashes of the binary and shaders.
        with tarfile.open(DATA/'stalls'/'sources.tar.gz') as tar:
            assert {'src/main.m','src/scroll.dream','build.sh'}.issubset(tar.getnames())
        return
    hashes=meta['source_sha256']
    if suite in OLD:
        with tarfile.open(DATA/OLD[suite]) as tar:
            for name,h in hashes.items():
                assert digest(tar.extractfile(name).read())==h,(suite,name)
    else:
        for name,h in hashes.items():
            assert digest((ROOT/name).read_bytes())==h,(suite,name)

def check_logs(folder):
    meta=json.loads((folder/'environment.json').read_text())
    expected={f'{label}-{i:02}' for i,row in enumerate(meta['schedule'],1) for label in row}
    logs=sorted(folder.glob('*-*.json'))
    assert {f.stem for f in logs}==expected,('incomplete experiment',folder)
    assert {f.name[:-7] for f in folder.glob('*.csv.gz')}==expected,('incomplete traces',folder)
    match_sources(folder.name,meta)
    runs=[]
    rows=process(folder,write=False,run_sink=runs)
    with TemporaryDirectory() as temp:
        csvfile=Path(temp)/'summary.csv'
        write_table(csvfile,rows)
        assert csvfile.read_bytes()==(folder/'summary.csv').read_bytes(),('summary mismatch',folder)
        write_table(csvfile,runs)
        assert csvfile.read_bytes()==(folder/'runs.csv').read_bytes(),('run table mismatch',folder)
    with (folder/'runs.csv').open() as source:
        samples=list(csv.DictReader(source))
        assert {s['trial'] for s in samples}==expected
    for s in samples:
        metadata=json.loads((folder/(s['trial']+'.json')).read_text())
        for k in ('callbacks','positive','submitted','zero','unknown'):
            assert int(s[k])==metadata[k]
    return len(logs),sum(float(r['wall_seconds']) for r in samples),sum(int(r['callbacks']) for r in samples)

def verify_excluded(folder):
    logs=sorted(folder.glob('*-*.json'))
    assert logs and any(json.loads(log.read_text())['exit_status'] for log in logs)
    for log in logs:
        meta=json.loads(log.read_text())
        trace=log.with_suffix('.csv.gz')
        assert digest(trace.read_bytes())==meta['trace_sha256']
        with gzip.open(trace,'rt') as source:
            assert len(list(csv.DictReader(source)))==meta['callbacks_total']
    print(f'{folder.relative_to(DATA)}: excluded {len(logs)} trials, hashes verified')

def diagnostics():
    binary=json.loads((DATA/'stream'/'environment.json').read_text())['executable']
    memory=DATA/'memory'
    rows=summarize_memory(memory,binary)
    with TemporaryDirectory() as temp:
        table=Path(temp)/'summary.csv'
        write_table(table,rows)
        assert table.read_bytes()==(memory/'summary.csv').read_bytes(),'memory summary mismatch'
    assert len(rows)==17 and len({r['file'] for r in rows})==17
    print(f'{len(rows)} per-process memory snapshots verified')
    n=0
    for item in sorted((DATA/'allocations').rglob('*.json')):
        meta=json.loads(item.read_text())
        file=item.with_suffix('.csv')
        assert digest(file.read_bytes())==meta['csv_sha256']
        with file.open() as f:
            stacks=list(csv.DictReader(f))
        assert sum(int(s['events']) for s in stacks)==meta['events']
        assert sum(int(s['events'])*int(s['block_bytes']) for s in stacks)==meta['bytes']
        assert meta['end_exclusive']-meta['begin']==meta['submissions']==120
        n+=1
    assert n==7
    print(f'{n} separate allocation profiles verified')
    files=sorted((DATA/'stacks').glob('*.json'))
    assert {f.stem for f in files}=={'classic','metal4','legacy','ahead'}
    for f in files:
        doc=json.loads(f.read_text())
        assert doc['binary_sha256']==binary
        assert count_stacks(doc['rows'])==doc['totals']
    print(f'{len(files)} stack profiles verified')

def main():
    if not __debug__: raise RuntimeError('Run without Python optimization flags')
    runs=callbacks=0
    seconds=0
    folders=sorted(d for d in DATA.iterdir() if (d/'environment.json').is_file()
                   and d.name!='interrupted-input')
    assert {d.name for d in folders}==set('stalls paths input motion faults pulses handoff stages verify_pulse idle latency soak stream'.split())
    for folder in folders:
        n,elapsed,m=check_logs(folder)
        runs+=n; seconds+=elapsed; callbacks+=m
        print(f'{folder.name}: {n} trials, {elapsed:.2f} s, {m} measured records')
    verify_excluded(DATA/'interrupted-input')
    for folder in sorted((DATA/'rejected').iterdir()):
        if folder.is_dir(): verify_excluded(folder)
    diagnostics()
    assert pacing_report()==(DATA/'soak'/'pacing.txt').read_text(), 'pacing report mismatch'
    print('Verified deadlines and displacement around zero-time reports.')
    print(f'{runs} accepted trials, {seconds:.2f} measured seconds, {callbacks} measured records')
    print('All accepted series have matching hashes, complete schedules and reproducible summaries.')

if __name__=='__main__': main()
