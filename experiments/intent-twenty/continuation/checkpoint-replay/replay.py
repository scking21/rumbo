"""Verify the checkpoint against the final ledger and regenerate a batch in each time stratum."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile
import zlib

def digest(raw):
    return hashlib.sha256(raw).hexdigest()
def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(',',':')).encode()
def replay(lab,checkpoint,comment):
    frozen=(lab/'freeze.json').read_bytes(); manifest=json.loads(frozen)
    for name,h in manifest['source_sha256'].items():
        if digest((lab/name).read_bytes())!=h:raise ValueError('Frozen source mismatch: '+name)
    rows=[json.loads(line) for line in (lab/'batches.jsonl').read_bytes().splitlines()]
    prev=digest(frozen);elapsed=cpu=0.0
    for i,r in enumerate(rows):
        if r['previous']!=prev or r['batch']!=i or r['seed_from']!=manifest['measured_start']+i*manifest['case_count_per_batch']:
            raise ValueError('Broken prefix or seed region')
        prev=digest(canonical({k:v for k,v in r.items() if k!='chain'}))
        if prev!=r['chain']:raise ValueError('Chain hash mismatch')
        elapsed+=r['end_monotonic']-r['start_monotonic'];cpu+=r['cpu_after']-r['cpu_before']
    i=checkpoint['batches']-1
    if rows[i]['chain']!=checkpoint['last_chain'] or checkpoint['freeze_sha256']!=digest(frozen):raise ValueError('Checkpoint mismatch')
    if not (rows[i]['end_utc']<=checkpoint['cutoff_utc']<rows[i+1]['end_utc']):raise ValueError('Cutoff row mismatch')
    close=json.loads((lab/'close.json').read_bytes())
    if close['head']!=prev or close['batches']!=len(rows):raise ValueError('Terminal receipt mismatch')
    indices=[]
    for j in range(12):
        l=j*len(rows)//12;u=(j+1)*len(rows)//12
        indices.append(l+int(digest(f'rumbo-halfhour-v1/{comment}/{j}'.encode()),16)%(u-l))
    wanted={f'{i:05}.z':i for i in indices}
    payload={}
    for path in sorted((lab/'shards').glob('*.zip')):
        with ZipFile(path) as archive:
            for key in set(wanted)&set(archive.namelist()):
                if key in payload:raise ValueError('Duplicate archive member')
                payload[key]=archive.read(key)
    if set(wanted)!=set(payload):raise ValueError('Missing selected payload')
    sys.path.insert(0,str(lab.resolve()))
    import run
    result=[]
    for i in indices:
        packed=payload[f'{i:05}.z'];raw=zlib.decompress(packed)
        if digest(packed)!=rows[i]['packed_sha256'] or digest(raw)!=rows[i]['raw_sha256'] or run.batch(i)!=raw:
            raise ValueError(f'Failed external replay {i}')
        result.append({'batch':i,'first_seed':rows[i]['seed_from'],'raw_sha256':digest(raw)})
    return {'comment_id':comment,'n_batches':len(rows),'cases':len(rows)*manifest['case_count_per_batch'],
            'completed_batch_wall_seconds':elapsed,'completed_batch_cpu_seconds':cpu,
            'first_to_last_seconds':rows[-1]['end_monotonic']-rows[0]['start_monotonic'],
            'first_utc':rows[0]['start_utc'],'last_utc':rows[-1]['end_utc'],'chain':prev,'prefix_chain':checkpoint['last_chain'],
            'selected':result,'replayed_cases':len(result)*manifest['case_count_per_batch']}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('lab',type=Path);p.add_argument('checkpoint',type=Path);p.add_argument('comment',type=Path)
    args=p.parse_args()
    print(json.dumps(replay(args.lab,json.loads(args.checkpoint.read_bytes()),json.loads(args.comment.read_bytes())['id']),indent=2,sort_keys=True))
