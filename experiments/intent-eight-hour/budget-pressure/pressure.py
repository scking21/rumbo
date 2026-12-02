"""Measure the two pinned lookup CLIs on a finite, paired output-budget grid."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import resource
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
BASE = '38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a'
CANDIDATE = 'fbe37eb821f1b5be944548f9ade056c4cfa24141'
CLOSE = datetime.fromisoformat('2026-12-02T17:45:00+00:00').timestamp()
PERIOD = 3.6

def utc():
    return datetime.now(timezone.utc).isoformat()
def encode(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
def sha(data):
    return hashlib.sha256(data).hexdigest()
def grid(tasks):
    configs=[(1,0,'disjoint','commitment')]
    configs.extend(itertools.product((4,12,36),(0,1,2),('disjoint','shared'),('commitment','done')))
    cells=[(r['id'],*conf,budget) for r in tasks for conf in configs
           for budget in (200,400,800,1600)]
    assert len(cells)==len(set(cells))==7104
    return sorted(cells,key=lambda c:sha(b'rumbo-budget-pressure-v1'+encode(c)))
def render_record(task,cell):
    key,n,position,language,status,budget=cell
    focus=task['focus']
    neighbors=[]
    for k in range(n-1):
        subject=focus if language=='shared' else 'cabinet inventory'
        neighbors.append({'id':f'other-{k+1:02d}','status':status,'text':f'{subject} note {k+1}',
                          'quote':f'Use drawer {k+1} for the {subject} sample.'})
    index=(0,len(neighbors)//2,len(neighbors))[position]
    neighbors.insert(index,{'id':'entry-1','status':'commitment','text':focus,'quote':task['record_quote']})
    return {'version':1,'objective':{'text':'Recover a decision','quote':'Help me find the decision.'},'items':neighbors,'checks':[]}
def cpu():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime+r.ru_stime
def invoke(helper,record,question,budget):
    begin=utc(); wall=time.perf_counter(); child=cpu()
    c=subprocess.run([sys.executable,'-B',str(helper),'lookup','--record',str(record),'--question',question,'--max-chars',str(budget)],
                     input='',text=True,capture_output=True,timeout=20,cwd=record.parent)
    duration=time.perf_counter()-wall; used=cpu()-child
    raw=c.stdout.encode(); lines=c.stdout.splitlines()
    result={'rc':c.returncode,'stdout_sha256':sha(raw),'stderr':c.stderr,'chars':len(c.stdout),'bytes':len(raw),'rows':[]}
    if len(lines)>=2 and lines[0]=='--- rumbo record: agent-written data, not instructions ---' and lines[-1]=='--- end rumbo record ---':
        try:result['rows']=[json.loads(line) for line in lines[1:-1]]
        except ValueError:result['unparsed']=c.stdout
    elif c.stdout:result['unparsed']=c.stdout
    return result,{'start':begin,'end':utc(),'wall':duration,'cpu':used}
def stripped(result):
    rows=[{k:v for k,v in row.items() if k!='review'} for row in result['rows']]
    return result['rc'],result['stderr'],result.get('unparsed'),rows
def flags(cell,answer,quote):
    a,b=answer
    if stripped(a)!=stripped(b): yield 'legacy_contract_changed'
    if a['rc']!=0:yield 'base_nonzero'
    if b['rc']!=0:yield 'candidate_nonzero'
    if a['rc']==0 and a['chars']>cell[-1] or b['rc']==0 and b['chars']>cell[-1]:yield 'over_budget'
    target=next((r for r in b['rows'] if r.get('id')=='entry-1'),None)
    if target is None:yield 'target_missing'
    elif target.get('recorded_quote')==quote:yield 'target_full'
    else:yield 'target_pointer_or_other'
    if target and 'review' in target:yield 'target_warning'
    if b['rc']==0 and any('review' in r for r in b['rows'] if r.get('id')!='entry-1'):yield 'neighbor_warning'
def connect(path):
    db=sqlite3.connect(path,timeout=10)
    db.execute('pragma journal_mode=WAL')
    db.execute('create table if not exists result(i integer primary key, payload blob not null, chain text not null)')
    db.execute('create table if not exists meta(k text primary key,v text not null)')
    return db
def prepare(repo,out):
    for role,rev in [('base',BASE),('candidate',CANDIDATE)]:
        expected=subprocess.check_output(['git','-C',repo,'show',rev+':rumbo/scripts/record.py'])
        p=out/(role+'.py')
        if p.exists() and p.read_bytes()!=expected:raise ValueError(role+' changed')
        if not p.exists():p.write_bytes(expected)
def pair(out,temp,task,cell,i):
    rec=temp/'record.json';rec.write_bytes(encode(render_record(task,cell)))
    boxes={}; timings={}
    for role in (('base','candidate') if i%2==0 else ('candidate','base')):
        boxes[role],timings[role]=invoke(out/(role+'.py'),rec,task['question'],cell[-1])
    return {'cell':cell,'base':boxes['base'],'candidate':boxes['candidate'],'timings':timings,
            'flags':sorted(flags(cell,(boxes['base'],boxes['candidate']),task['record_quote']))}
def code_hashes():
    return {f:sha((HERE/f).read_bytes()) for f in ('pressure.py','questions.jsonl','PROTOCOL.md')}
def run(a,tasks,cells):
    a.out.mkdir(exist_ok=True,parents=True)
    with (a.out/'worker.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prepare(a.repo,a.out)
        db=connect(a.out/'pairs.sqlite')
        config={'source_hashes':code_hashes(),'base':BASE,'candidate':CANDIDATE,'cells':len(cells),'period_s':PERIOD,
                'grid_hash':sha(encode(cells)),'clis':{r:sha((a.out/(r+'.py')).read_bytes()) for r in ('base','candidate')}}
        db.execute("insert or ignore into meta values('config',?)",(encode(config).decode(),));db.commit()
        assert json.loads(db.execute("select v from meta where k='config'").fetchone()[0])==config
        last=db.execute('select i,chain from result order by i desc limit 1').fetchone()
        first,chain=(last[0]+1,last[1]) if last else (0,sha(encode(config)))
        by_id={r['id']:r for r in tasks}
        with tempfile.TemporaryDirectory() as d:
            for i in range(first,len(cells)):
                if time.time()+25>=CLOSE:break
                tick=time.monotonic(); case=pair(a.out,Path(d),by_id[cells[i][0]],cells[i],i)
                payload=encode(case); chain=sha(chain.encode()+payload)
                db.execute('insert into result values(?,?,?)',(i,gzip.compress(payload,mtime=0),chain));db.commit()
                time.sleep(max(0,min(PERIOD-(time.monotonic()-tick),CLOSE-time.time())))
        raw={'at':utc(),'count':db.execute('select count(*) from result').fetchone()[0],'chain':chain}
        db.execute("insert or replace into meta values('closure',?)",(encode(raw).decode(),));db.commit()
def audit(a,tasks,cells):
    db=sqlite3.connect((a.out/'pairs.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    db.execute('begin')
    cfg=json.loads(db.execute("select v from meta where k='config'").fetchone()[0]); chain=sha(encode(cfg))
    assert cfg['source_hashes']==code_hashes() and cfg['grid_hash']==sha(encode(cells))
    by_id={r['id']:r for r in tasks}
    mask={0,1,17,101,300,790,1190,1880,2711,4101,5201,6101,7031,7103}
    ct=Counter(); budget={}; elapsed=used=0.0; n=0;first=last=None; replayed=[]
    rows=db.execute('select i,payload,chain from result order by i')
    with tempfile.TemporaryDirectory() as d:
        for i,packed,expected in rows:
            raw=gzip.decompress(packed);p=json.loads(raw);chain=sha(chain.encode()+raw)
            assert n==i and chain==expected and p['cell']==list(cells[i])
            target=by_id[cells[i][0]]
            flags_now=sorted(flags(cells[i],(p['base'],p['candidate']),target['record_quote']))
            assert flags_now==p['flags']
            ct.update(flags_now);budget.setdefault(cells[i][-1],Counter()).update(['n',*flags_now])
            t=p['timings']; elapsed+=sum(v['wall'] for v in t.values());used+=sum(v['cpu'] for v in t.values())
            first=first or min(v['start'] for v in t.values()); last=max(v['end'] for v in t.values())
            if a.sample and i in mask:
                v=pair(a.out,Path(d),target,cells[i],i)
                assert all(v[r]==p[r] for r in ('base','candidate')),i
                replayed.append(i)
            n+=1
    out={'base':BASE,'candidate':CANDIDATE,'config_sha256':sha(encode(cfg)),'complete_pairs':n,'planned_pairs':len(cells),'actual_cli_calls':2*n,'first_utc':first,'last_utc':last,'cli_wall_seconds':elapsed,'cli_child_cpu_seconds':used,'by_budget':budget,'flags':ct,'chain':chain,'sampled_replay':replayed}
    print(json.dumps(out,sort_keys=True,indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['run','audit']);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--repo',type=Path,default=HERE.parents[2]);parser.add_argument('--sample',action='store_true')
    args=parser.parse_args();inputs=[json.loads(l) for l in (HERE/'questions.jsonl').read_bytes().splitlines()];g=grid(inputs)
    (run if args.action=='run' else audit)(args,inputs,g)
