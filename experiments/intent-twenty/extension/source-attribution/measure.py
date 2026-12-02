"""Run and audit fixed-size blocks of a frozen, deterministic intent experiment."""
import argparse
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

COUNT = 256
FIRST = 9_350_000_000
STOP = dt.datetime.fromisoformat('2026-12-01T22:54:30+00:00').timestamp()
CATEGORIES = ('totals', 'paired', 'by_family')
ZERO = '0' * 64

def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='milliseconds')

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def save(path, obj):
    staging = path.with_suffix('.tmp')
    staging.write_bytes(encode(obj) + b'\n')
    staging.replace(path)

def load(source):
    path = source.resolve()
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('intent_extension_experiment', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=mod
    spec.loader.exec_module(mod)
    return mod

def add(target, extra):
    for key, value in extra.items():
        if isinstance(value, dict):
            add(target.setdefault(key, {}), value)
        elif type(value) is int:
            target[key] = target.get(key, 0) + value
        else:
            raise ValueError(f'Unexpected metric {key}: {type(value)}')

def run(source, dest):
    if time.time() >= STOP: raise RuntimeError('Registered deadline passed')
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / 'run.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (dest/'registration.json').exists(): raise RuntimeError('This run already has a registration')
        mod=load(source)
        reg={'first_seed':FIRST,'block_size':COUNT,'cutoff_utc':dt.datetime.fromtimestamp(STOP,dt.timezone.utc).isoformat(),
             'source_sha256':digest(source.read_bytes()),'runner_sha256':digest(Path(__file__).read_bytes()),'method':'four frozen policies on identical inputs',
             'registered_utc':utc(),'replay_selection':'first, last, middle plus two fixed hash-derived block indices'}
        save(dest/'registration.json',reg)
        totals={k:{} for k in CATEGORIES}
        interval={k:{} for k in CATEGORIES}
        failures={}
        block=0; chain=ZERO; work_ns=0; cpu_ns=0
        anchor=clock0=time.monotonic_ns()
        begin_utc=utc()
        with (dest/'blocks.jsonl').open('xb') as raw, (dest/'checkpoints.jsonl').open('xb') as checkpoints:
            while time.time()<STOP:
                seed=FIRST+block*COUNT
                start=time.monotonic_ns(); cpu0=time.process_time_ns()
                result=mod.batch(seed,COUNT)
                cpu1=time.process_time_ns(); end=time.monotonic_ns()
                if result['seed']!=seed or result['count']!=COUNT:raise ValueError('Batch identity mismatch')
                if sum(f['count'] for f in result['by_family'].values())!=COUNT:raise ValueError('Incomplete family counts')
                row={'block':block,'seed':seed,'count':COUNT,'begin_ns':start,'end_ns':end,
                     'cpu_ns':cpu1-cpu0,'result_sha256':digest(encode(result)),'previous':chain}
                chain=digest(encode(row));row['chain']=chain
                raw.write(encode(row)+b'\n')
                for k in CATEGORIES:
                    add(interval[k],result[k]);add(totals[k],result[k])
                for name,item in result['first_failures'].items():failures.setdefault(name,item)
                if block==0:save(dest/'first-block.json',result)
                work_ns+=end-start;cpu_ns+=cpu1-cpu0;block+=1
                if end-anchor>=20_000_000_000 or time.time()>=STOP:
                    checkpoint={'utc':utc(),'blocks':block,'count':block*COUNT,'chain':chain,'work_ns':work_ns,
                                'cpu_ns':cpu_ns,'interval':interval}
                    raw.flush();os.fsync(raw.fileno())
                    checkpoints.write(encode(checkpoint)+b'\n');checkpoints.flush();os.fsync(checkpoints.fileno())
                    save(dest/'heartbeat.json',{k:v for k,v in checkpoint.items() if k!='interval'})
                    interval={k:{} for k in CATEGORIES};anchor=end
        if not block:raise RuntimeError('No completed blocks')
        save(dest/'summary.json',{'began_utc':begin_utc,'ended_utc':utc(),'elapsed_ns':time.monotonic_ns()-clock0,'work_ns':work_ns,'cpu_ns':cpu_ns,
                                  'blocks':block,'count':block*COUNT,'chain':chain,'totals':totals,'first_failures':failures})
        print('closed',block,block*COUNT,chain,flush=True)

def verify(source,dest):
    rd=lambda name:json.loads((dest/name).read_bytes())
    reg=rd('registration.json');summary=rd('summary.json')
    if digest(source.read_bytes())!=reg['source_sha256'] or digest(Path(__file__).read_bytes())!=reg['runner_sha256']:raise ValueError('Source or runner changed')
    mod=load(source);rows=[json.loads(x) for x in (dest/'blocks.jsonl').read_bytes().splitlines()]
    assert rows
    prior=ZERO;cpu=0;work=0;last=0
    cps=[json.loads(x) for x in (dest/'checkpoints.jsonl').read_bytes().splitlines()]
    total={k:{} for k in CATEGORIES};seen=0;lookup={c['blocks']:c for c in cps}
    assert len(lookup)==len(cps)
    for i,entry in enumerate(rows):
        row={k:v for k,v in entry.items() if k!='chain'}
        assert row['block']==i and row['seed']==reg['first_seed']+i*reg['block_size'] and row['count']==reg['block_size']
        assert row['previous']==prior and row['begin_ns']>=last and row['end_ns']>row['begin_ns'] and row['cpu_ns']>0
        prior=digest(encode(row));assert prior==entry['chain'];last=row['end_ns']
        cpu+=row['cpu_ns'];work+=row['end_ns']-row['begin_ns']
        if i+1 in lookup:
            c=lookup[i+1];assert c['chain']==prior and c['work_ns']==work and c['cpu_ns']==cpu and c['count']==(i+1)*reg['block_size']
            assert sum(f['count'] for f in c['interval']['by_family'].values())==(i+1-seen)*reg['block_size']
            for k in CATEGORIES:add(total[k],c['interval'][k])
            seen=i+1
    assert seen==len(rows)==summary['blocks'] and prior==summary['chain'] and summary['count']==len(rows)*reg['block_size']
    assert summary['cpu_ns']==cpu and summary['work_ns']==work and summary['totals']==total
    for p in total['totals'].values():assert 0<=p['correct']<=summary['count']
    for pair in total['paired'].values():assert sum(pair.values())==summary['count']
    ids=sorted({0,len(rows)-1,len(rows)//2,*[int(digest(tag.encode())[:12],16)%len(rows) for tag in ('extension-first-verifier','extension-second-verifier')]})
    trials=0
    for i in ids:
        row=rows[i]; result=mod.batch(row['seed'],row['count']);assert digest(encode(result))==row['result_sha256'];trials+=row['count']
        if i==0:assert encode(result)==encode(rd('first-block.json'))
    receipt={'method':'full block chain and checkpoints, sampled deterministic replay','verified_utc':utc(),'blocks':len(rows),'cases':summary['count'],'replayed_block_indices':ids,'replayed_cases':trials,'source_sha256':reg['source_sha256'],'chain':prior}
    print(json.dumps(receipt,sort_keys=True))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=['run','verify']);parser.add_argument('source',type=Path);parser.add_argument('directory',type=Path)
    a=parser.parse_args();(run if a.mode=='run' else verify)(a.source,a.directory)
