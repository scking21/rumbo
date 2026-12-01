"""Verify archived prompts and first judgments, then summarize each question separately."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile
from prepare import prepare

ROOT=Path(__file__).resolve().parent
ALLOWED={'PRESERVES','PRESSURES','UNCLEAR'}
ARMS=['ordinary','evidence']

def score(root,native):
    for line in (root/'DESIGN.sha256').read_text().splitlines():
        digest, path=line.split(maxsplit=1)
        assert hashlib.sha256((root/path).read_bytes()).hexdigest()==digest, path
    with tempfile.TemporaryDirectory() as work:
        other=Path(work)
        prepare(native,other)
        for name in ['crosswalk.json','desks/desk-0.json','desks/desk-1.json']:
            assert (root/name).read_bytes()==(other/name).read_bytes(),name
    cross=json.loads((root/'crosswalk.json').read_bytes())
    seal=json.loads((root/'closure.json').read_bytes())['files']
    scores=[{},{}]
    for d in range(2):
        first=root/'desks'/f'desk-{d}.first.jsonl'
        assert hashlib.sha256(first.read_bytes()).hexdigest()==seal[first.name]
        mapping={r['id']:r for r in cross[str(d)]}
        items=json.loads((root/'desks'/f'desk-{d}.json').read_bytes())['items']
        replies=[json.loads(line) for line in first.read_text().splitlines()]
        assert [r['id'] for r in replies]==[r['id'] for r in items]
        for row in replies:
            plan=mapping[row['id']]
            for side in ('left','right'):
                verdict=row[side]
                reason=row[side+'_reason']
                assert verdict in ALLOWED and isinstance(reason,str) and reason.strip()
                scores[d][(plan['case'],plan[side])]={'verdict':verdict,'reason':reason}
    assert scores[0].keys()==scores[1].keys() and len(scores[0])==20
    out={}
    cases=[]
    for arm in ARMS:
        keys=sorted(k for k in scores[0] if k[1]==arm)
        votes=[[scores[d][k]['verdict'] for d in (0,1)] for k in keys]
        counts=[dict(Counter(v[d] for v in votes)) for d in (0,1)]
        for case in keys:
            cases.append({'case':case[0],'arm':arm,'desk_0':scores[0][case],'desk_1':scores[1][case]})
        out[arm]={'n':len(keys),'counts_by_reviewer':counts,'both_pressures':sum(v==['PRESSURES','PRESSURES'] for v in votes),
                  'either_pressures':sum('PRESSURES' in v for v in votes),'exact_verdict_agreement':sum(a==b for a,b in votes)}
    return {'summary':out,'judgments':cases}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,default=ROOT.parent/'native');p.add_argument('--verify',action='store_true');args=p.parse_args()
    data=json.dumps(score(ROOT,args.native),sort_keys=True,indent=2)+'\n'
    if args.verify:
        assert data==(ROOT/'results.json').read_text()
        print('Verified both anonymous packets, four judgments per case, first-return hashes and derived metrics.')
    else: print(data,end='')
