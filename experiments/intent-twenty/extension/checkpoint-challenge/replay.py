"""Use the published GitHub checkpoint comment ID to choose fresh replay challenges."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
LAB=HERE.parent.parent
def digest(data):
    return hashlib.sha256(data).hexdigest()
def selected(name,number,total):
    if total<2:raise ValueError('Need two or more batches per lane')
    distinct=int.from_bytes(hashlib.sha256(('rumbo-verify-v1/'+name).encode()).digest()[:8],'big')%total
    value=int(digest(f'rumbo-checkpoint-challenge-v1/{number}/{name}'.encode()),16)%total
    return (value+1)%total if distinct==value else value
def one(archive,anchor,number,name):
    sys.path.insert(0,str(LAB))
    from campaign import encode,load_lane
    tip=anchor['tips'][name]
    with gzip.open(archive/'ledger'/name/'batches.jsonl.gz','rt') as fh:
        rows=[json.loads(s) for s in fh]
    n=tip['batches']; end=rows[n-1]
    if end['chain']!=tip['chain'] or end['first_seed']+end['trials']!=tip['next_seed']:
        raise ValueError('Archive does not contain the published anchor')
    i=selected(name,number,n);batch=rows[i];module=load_lane(name)
    h=hashlib.sha256();cells={}
    for seed in range(batch['first_seed'],batch['first_seed']+batch['trials']):
        row=module.trial(seed)
        h.update(encode(row)+b'\n')
        a=encode(row['baseline'])==encode(row['gold'])
        b=encode(row['candidate'])==encode(row['gold'])
        pos=0 if a and b else 1 if a else 2 if b else 3
        cells.setdefault(row['slice'],[0,0,0,0])[pos]+=1
    if h.hexdigest()!=batch['result_sha256'] or cells!=batch['slices']:
        raise ValueError('Changed trial bytes or paired results: '+name)
    return {'lane':name,'batch':i,'prefix_batches':n,'first_seed':batch['first_seed'],'trials':batch['trials'],'result_sha256':h.hexdigest()}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path);p.add_argument('anchor',type=Path)
    p.add_argument('comment_id',type=int);p.add_argument('--lane')
    a=p.parse_args()
    anchor=json.loads(a.anchor.read_bytes())
    if a.comment_id<1 or anchor['attempt']!=2 or anchor['scope']!='prefix' or len(anchor['tips'])!=20:
        raise ValueError('Invalid checkpoint identity')
    if a.lane:
        result=one(a.archive,anchor,a.comment_id,a.lane)
    else:
        for line in (LAB/'results/SOURCE_SHA256SUMS').read_text().splitlines():
            expected,n=line.split('  ',1)
            if digest((LAB/n).read_bytes())!=expected:raise ValueError('Frozen source mismatch: '+n)
        def run(name):
            cmd=[sys.executable,'-B',str(Path(__file__).resolve()),str(a.archive),str(a.anchor),str(a.comment_id),'--lane',name]
            return json.loads(subprocess.check_output(cmd,env={**os.environ,'PYTHONHASHSEED':'0'},timeout=90))
        with ThreadPoolExecutor(max_workers=4) as pool:
            records=list(pool.map(run,sorted(anchor['tips'])))
        result={'github_comment_id':a.comment_id,'anchor_sha256':digest(a.anchor.read_bytes()),
                'lanes':records,'sampled_cases':sum(r['trials'] for r in records)}
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__=='__main__':main()
