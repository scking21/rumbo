"""Recompute an assigned parity of batches while the recorded ledger is being produced."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import time

def now():
    return dt.datetime.now(dt.timezone.utc)
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()
def run(lab, out, lane, deadline):
    sys.path.insert(0,str(lab.resolve()))
    import run as frozen
    freeze=(lab/'freeze.json').read_bytes()
    manifest=json.loads(freeze)
    for name, digest in manifest['source_sha256'].items():
        assert sha((lab/name).read_bytes())==digest
    timeline=out/f'lane-{lane}.jsonl'
    start=now(); cpu=time.process_time(); last=None; count=0
    chain=sha(freeze)
    with timeline.open('x',buffering=1) as ledger, (lab/'batches.jsonl').open('rb') as original:
        while now()<deadline:
            position=original.tell()
            line=original.readline()
            if not line.endswith(b'\n'):
                original.seek(position)
                if (lab/'close.json').exists():break
                time.sleep(.25)
                continue
            row=json.loads(line); i=row['batch']
            if i%2!=lane: continue
            assert i==lane+count*2
            calc=sha(frozen.batch(i))
            if calc!=row['raw_sha256']:
                raise ValueError(f'outcome mismatch at batch {i}: {calc}')
            result={'batch':i,'observed_utc':now().isoformat(),'raw_sha256':calc,'recorded_chain':row['chain'],'previous':chain}
            chain=sha(canonical(result)); result['chain']=chain
            ledger.write(json.dumps(result,separators=(',',':'))+'\n')
            count+=1;last=i
    receipt={'lane':lane,'first_utc':start.isoformat(),'last_utc':now().isoformat(),'batches_reproduced':count,
             'last_batch':last,'process_cpu_seconds':time.process_time()-cpu,'chain':chain,
             'target_close_seen':(lab/'close.json').exists(),'freeze_sha256':sha(freeze)}
    (out/f'lane-{lane}.json').write_text(json.dumps(receipt,indent=2)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('lab',type=Path); p.add_argument('out',type=Path)
    p.add_argument('lane',type=int,choices=[0,1]);p.add_argument('deadline',type=dt.datetime.fromisoformat)
    a=p.parse_args();run(a.lab,a.out,a.lane,a.deadline)
