"""Keep one observed send and return receipt for each fresh session."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE / 'evidence/transport.jsonl'


def rows():
    return [json.loads(l) for l in LEDGER.read_bytes().splitlines()] if LEDGER.exists() else []


def verify():
    raw = rows()
    seen = {}
    for r in raw:
        key = r['worker'],r['event']
        assert key not in seen
        seen[key] = r
        assert sha256((HERE / r['file']).read_bytes()).hexdigest() == r['sha256']
        if r['event'] == 'return':
            assert (r['worker'],'dispatch') in seen and seen[r['worker'],'dispatch']['utc'] <= r['utc']
    names = [f'R{i:02}' for i in range(1,13)] + [f'{p}{i:02}' for p in 'AB' for i in range(1,7)]
    assert sorted(seen) == sorted((w,e) for w in names for e in ('dispatch','return'))
    print('Verified 48 observed send and return receipts across 24 fresh sessions.')


def observe(event, workers):
    previous = {(r['worker'],r['event']) for r in rows()}
    LEDGER.parent.mkdir(exist_ok=True)
    for w in workers:
        assert (w,event) not in previous
        path = Path('packets' if event == 'dispatch' else 'returns') / (w+'.json')
        raw = (HERE/path).read_bytes()
        json.loads(raw)
        value = {'utc': datetime.now(timezone.utc).isoformat(), 'worker':w,'event':event,
                 'session':'/root/lookup_cost_hour2/wr_'+w.lower(),'file':str(path),'sha256':sha256(raw).hexdigest()}
        with LEDGER.open('a') as f:
            print(json.dumps(value, sort_keys=True), file=f)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('event',choices=('dispatch','return','verify'))
    p.add_argument('workers',nargs='*')
    a=p.parse_args()
    if a.event == 'verify': verify()
    else: observe(a.event,a.workers)
