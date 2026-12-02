"""Deterministic paired batch evaluator; uses wall time only for run boundaries."""
import argparse, datetime as dt, hashlib, json, os, pathlib, sys, time, zlib
from scenarios import case,FAMILIES,OUT
from policies import evaluate,names
from fixtures import validate
ROOT=pathlib.Path(__file__).resolve().parent
N=24*160
SELECTED=[0,17,79,151]
FILES=['scenarios.py','policies.py','fixtures.py','run.py','analysis.py','protocol.md']
MEASURE_BASE=1<<48
PILOT_BASE=1<<40
CUT='2026-12-02T00:06:10+00:00'
def canon(x): return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def sha(x): return hashlib.sha256(x).hexdigest()
def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')
def write_new(path,buf):
    with path.open('xb') as f:
        f.write(buf)
        f.flush()
        os.fsync(f.fileno())
def corpus_id():
    return {f:sha((ROOT/f).read_bytes()) for f in FILES}
def batch(b,base=MEASURE_BASE):
    buf=bytearray()
    for i in range(N):
        s,turns,gold=case(base+b*N+i,FAMILIES[i%len(FAMILIES)])
        buf.extend(OUT.index(v) for v in (gold,*evaluate(s,turns)))
    return bytes(buf)
def prep():
    fixture=validate()
    trial=batch(0,PILOT_BASE)
    manifest=dict(protocol=1,source_sha256=corpus_id(),case_count_per_batch=N,families=FAMILIES,
                  outcomes=OUT,policies=names,pilot_start=PILOT_BASE,pilot_count=N,measured_start=MEASURE_BASE,
                  raw_width=1+len(names),selected_replays=SELECTED,close_utc=CUT,created_utc=now(),
                  manual_fixtures=fixture,pilot_raw_sha256=sha(trial),python=sys.version)
    write_new(ROOT/'freeze.json',canon(manifest)+b'\n')
    print('freeze',sha((ROOT/'freeze.json').read_bytes()),flush=True)
def run():
    freeze=(ROOT/'freeze.json').read_bytes()
    assert json.loads(freeze)['source_sha256']==corpus_id()
    path=ROOT/'raw'
    path.mkdir()
    chain=sha(freeze)
    start=time.monotonic()
    utc_start=now()
    deadline=time.monotonic()+dt.datetime.fromisoformat(CUT).timestamp()-time.time()
    cpu=time.process_time()
    print('measured start',utc_start,'monotonic',start,'cpu',cpu,'manifest',chain,flush=True)
    with (ROOT/'batches.jsonl').open('xb') as ledger:
        b=0
        while time.monotonic()<deadline-1.5:
            t=time.monotonic()
            c=time.process_time()
            u=now()
            raw=batch(b)
            packed=zlib.compress(raw,4)
            write_new(path/f'{b:05}.z',packed)
            row=dict(batch=b,start_utc=u,end_utc=now(),start_monotonic=t,end_monotonic=time.monotonic(),
                     cpu_before=c,cpu_after=time.process_time(),seed_from=MEASURE_BASE+b*N,
                     raw_sha256=sha(raw),packed_sha256=sha(packed),previous=chain)
            chain=sha(canon(row))
            ledger.write(canon(dict(row,chain=chain))+b'\n')
            ledger.flush()
            os.fsync(ledger.fileno())
            if b%100==0: print('checkpoint',b,now(),chain,flush=True)
            b+=1
            # Yield 35% of compute wall time to neighboring tasks, with a short cap.
            time.sleep(max(0,min(.25,(time.monotonic()-t)*.35,deadline-time.monotonic())))
    write_new(ROOT/'close.json',canon(dict(start_utc=utc_start,end_utc=now(),start_monotonic=start,
              end_monotonic=time.monotonic(),cpu_start=cpu,cpu_end=time.process_time(),batches=b,head=chain))+b'\n')
    print('closed',b,chain,flush=True)
def verify(replay_all=False):
    f=(ROOT/'freeze.json').read_bytes()
    manifest=json.loads(f)
    assert corpus_id()==manifest['source_sha256']
    chain=sha(f)
    prev_m=0
    replays=[]
    count=0
    with (ROOT/'batches.jsonl').open() as ledger:
        for b,line in enumerate(ledger):
            row=json.loads(line)
            expected_chain=row.pop('chain')
            assert row['previous']==chain and row['batch']==b and row['seed_from']==MEASURE_BASE+b*N
            assert row['start_monotonic']>=prev_m and row['end_monotonic']>=row['start_monotonic']
            prev_m=row['end_monotonic']
            chain=sha(canon(row))
            assert chain==expected_chain
            packed=(ROOT/'raw'/f'{b:05}.z').read_bytes()
            raw=zlib.decompress(packed)
            assert sha(packed)==row['packed_sha256'] and sha(raw)==row['raw_sha256'] and len(raw)==N*(len(names)+1)
            if b in SELECTED or replay_all:
                assert raw==batch(b)
                replays.append(b)
            count+=1
    closed=json.loads((ROOT/'close.json').read_text())
    assert closed['head']==chain and closed['batches']==count and len(list((ROOT/'raw').glob('*.z')))==count
    assert all(k in replays for k in SELECTED)
    assert validate()==[dict(v,predictions=tuple(v['predictions'])) for v in manifest['manual_fixtures']]
    print(json.dumps(dict(batches=count,cases=count*N,head=chain,regenerated=replays,
          wall_seconds=closed['end_monotonic']-closed['start_monotonic'],cpu_seconds=closed['cpu_end']-closed['cpu_start'])))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prep','run','verify','verify-all'])
    a=p.parse_args().action
    if a=='prep':prep()
    elif a=='run':run()
    else:verify(a=='verify-all')
