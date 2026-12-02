"""Record the wall-clock observations and hashes for each fresh packet and first return."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent

def load(p):return [json.loads(x) for x in p.read_bytes().splitlines()] if p.exists() else []

def main(a):
    w=a.work;log=w/'evidence/transport.jsonl';log.parent.mkdir(exist_ok=True,parents=True)
    rows=load(log);seen={(r['worker'],r['event']):r for r in rows}
    if a.event=='verify':
        names={f'{p}{i:02}' for p,n in [('T',4),('K',4),('L',4),('R',12),('A',12),('B',12)] for i in range(1,n+1)}
        assert len(rows)==len(seen)==2*len(names) and set(seen)=={(n,e) for n in names for e in ('send','return')}
        active=Counter()
        for (name,event),r in seen.items():
            assert sha256((w/r['file']).read_bytes()).hexdigest()==r['sha256']
            if event=='return':
                duration=(datetime.fromisoformat(r['utc'])-datetime.fromisoformat(seen[name,'send']['utc'])).total_seconds()
                assert duration>=0;active[name[0]]+=duration
        return {'events':len(rows),'sessions':len(names),'observed_session_seconds':active,
                'first_send':min(r['utc'] for r in rows if r['event']=='send'),
                'last_return':max(r['utc'] for r in rows if r['event']=='return')}
    for n in a.workers:
        if (n,a.event) in seen:raise ValueError(f'Repeated {a.event} for {n}')
        file=Path('packets' if a.event=='send' else 'returns')/(n+'.json')
        raw=(w/file).read_bytes();json.loads(raw)
        r={'event':a.event,'worker':n,'file':str(file),'sha256':sha256(raw).hexdigest(),
           'session':'/root/lookup_cost_hour2/ch_'+n.lower(),'utc':datetime.now(timezone.utc).isoformat()}
        with log.open('a') as f:print(json.dumps(r,sort_keys=True),file=f)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('event',choices=('send','return','verify'))
    p.add_argument('workers',nargs='*');p.add_argument('--work',type=Path,default=HERE);r=main(p.parse_args())
    if r:print(json.dumps(r,sort_keys=True,indent=2))
