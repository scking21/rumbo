"""Verify chain and byte agreement for the two separately recomputed batch partitions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def digest(data):
    return hashlib.sha256(data).hexdigest()

def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(',',':')).encode()

def check(lab, receipts):
    base_hash=digest((lab/'freeze.json').read_bytes())
    freeze=json.loads((lab/'freeze.json').read_bytes())
    main=[json.loads(l) for l in (lab/'batches.jsonl').read_bytes().splitlines()]
    close=json.loads((lab/'close.json').read_bytes())
    assert len(main)==close['batches'] and main[-1]['chain']==close['head']
    union=set()
    counts=[]
    for lane in range(2):
        chain=base_hash
        seen=[]
        for line in (receipts/f'lane-{lane}.jsonl').read_bytes().splitlines():
            row=json.loads(line)
            i=row['batch']
            assert i==lane+2*len(seen) and i not in union and i<len(main)
            assert row['previous']==chain and row['raw_sha256']==main[i]['raw_sha256'] and row['recorded_chain']==main[i]['chain']
            chain=digest(canonical({k:v for k,v in row.items() if k!='chain'}))
            assert row['chain']==chain
            seen.append(i)
            union.add(i)
        r=json.loads((receipts/f'lane-{lane}.json').read_bytes())
        assert r['lane']==lane and r['last_batch']==seen[-1] and r['batches_reproduced']==len(seen)
        assert r['chain']==chain and r['freeze_sha256']==base_hash and r['process_cpu_seconds']>=0
        counts.append(r)
    unit=freeze['case_count_per_batch']
    return {'recorded_batches':len(main),'reproduced_batches':len(union),'recorded_cases':len(main)*unit,
            'reproduced_cases':len(union)*unit,'complete':len(union)==len(main),'missing_batch_indices':sorted(set(range(len(main)))-union),
            'total_replay_cpu_seconds':sum(x['process_cpu_seconds'] for x in counts),
            'started_utc':min(c['first_utc'] for c in counts),'finished_utc':max(c['last_utc'] for c in counts),
            'lanes':counts,'original_final_chain':close['head']}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lab',type=Path,default=ROOT.parent/'temporal-state')
    p.add_argument('--receipts',type=Path,default=ROOT)
    p.add_argument('--verify',action='store_true')
    args=p.parse_args();data=check(args.lab,args.receipts)
    serialized=json.dumps(data,sort_keys=True,indent=2)+'\n'
    if args.verify:
        assert (args.receipts/'results.json').read_text()==serialized
        print(f"Checked {data['reproduced_batches']:,} of {data['recorded_batches']:,} batch regenerations against the source ledger.")
    else:
        print(serialized,end='')
