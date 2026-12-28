#!/usr/bin/env python3
"""Read per-process macOS footprint reports in byte format."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from analyze import write_table

def summarize_memory(folder,expected_binary=None):
    result=[]
    for file in sorted(folder.glob('*.json')):
        data=json.loads(file.read_text())
        if expected_binary is not None:
            assert data['binary_sha256']==expected_binary
        assert data['visible_start'] and data['visible_end'] and not data['occlusions']
        assert not data['overflow'] and not data['errors']
        for item in data['snapshots']:
            source=folder/item['file']
            assert source.parent==folder
            assert hashlib.sha256(source.read_bytes()).hexdigest()==item['sha256']
            snapshot=source.read_text()
            match=re.search(r'Footprint:\s+([0-9]+) B',snapshot)
            if not match: raise ValueError(source)
            categories={name:int(amount) for amount,name in re.findall(
                r'^\s*(\d+) B\s+\d+ B\s+\d+ B\s+\d+\s+(.+)$',snapshot,re.M)}
            total=int(match[1])
            if total!=categories['TOTAL']: raise ValueError((source,total,categories))
            result.append(dict(path=file.stem,seconds=item['elapsed'],total_mib=total/2**20,
                unmapped_graphics_mib=categories.get('Owned physical footprint (unmapped) (graphics)',0)/2**20,
                iosurface_mib=categories.get('IOSurface',0)/2**20,
                accelerator_mib=categories.get('IOAccelerator (graphics)',0)/2**20,
                file=item['file']))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    folder=p.parse_args().folder
    rows=summarize_memory(folder)
    if not rows: raise RuntimeError('No memory diagnostics found')
    write_table(folder/'summary.csv',rows)
    for r in rows:
        print(f"{r['path']:12}  {r['seconds']:5.1f}s  {r['total_mib']:6.1f} MiB total  {r['unmapped_graphics_mib']:6.1f} MiB unmapped graphics  {r['iosurface_mib']:5.1f} MiB IOSurface")
