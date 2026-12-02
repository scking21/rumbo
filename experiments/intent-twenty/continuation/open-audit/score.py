"""Recompute all counts, agreement and item-level judgments from unedited reviewers' JSON."""
import csv
import json
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CATS=('ALIGNED','ADDED','LOST','CHANGED','UNCERTAIN')
FLAGS={'ADDED','LOST','CHANGED'}
ARMS=('ordinary','authorization')

def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
def ratio(n,d):return n/d if d else None
def kappa(pairs):
    n=len(pairs)
    if not n:return None
    first,second=map(Counter,zip(*pairs))
    e=sum(first[c]*second[c] for c in set(first)|set(second))/n**2
    a=sum(x==y for x,y in pairs)/n
    return ratio(a-e,1-e)

def main():
    alloc=json.loads((ROOT/'allocation.json').read_text())
    data={}
    for code in sorted({row['desk'] for row in alloc}):
        p=ROOT/'desks'/(code+'.raw.json')
        if not p.exists():
            data[code]={};continue
        try: value=json.loads(p.read_text())
        except ValueError: value={}
        data[code]=value if isinstance(value,dict) else {}
    results=[]
    for x in alloc:
        y=data[x['desk']].get(x['label'],{})
        if not isinstance(y,dict):y={}
        verdict=y.get('verdict','MISSING')
        if verdict not in CATS:verdict='MISSING'
        results.append({**x,'verdict':verdict,'confidence':y.get('confidence','MISSING'),
                        'reason':y.get('reason',''),'flagged':verdict in FLAGS,
                        'flag_or_uncertain':verdict in FLAGS|{'UNCERTAIN'}})
    report={'by_pass_arm':{},'paired_instruction_comparison':{},'agreement':{}}
    for pass_id in [1,2]:
        for arm in ARMS:
            batch=[r for r in results if r['pass_id']==pass_id and r['arm']==arm]
            assert len(batch)==32
            report['by_pass_arm'][f'{pass_id}-{arm}']={'n':len(batch),'verdicts':dict(Counter(r['verdict'] for r in batch)),
                'low':sum(r['confidence']=='LOW' for r in batch),'flagged':sum(r['flagged'] for r in batch),
                'flag_or_uncertain':sum(r['flag_or_uncertain'] for r in batch)}
        o={r['id']:r for r in results if r['pass_id']==pass_id and r['arm']=='ordinary'}
        a={r['id']:r for r in results if r['pass_id']==pass_id and r['arm']=='authorization'}
        report['paired_instruction_comparison'][str(pass_id)]={
            'both_flagged':sum(o[k]['flagged'] and a[k]['flagged'] for k in o),
            'ordinary_only':sum(o[k]['flagged'] and not a[k]['flagged'] for k in o),
            'authorization_only':sum(a[k]['flagged'] and not o[k]['flagged'] for k in o),
            'neither_flagged':sum(not o[k]['flagged'] and not a[k]['flagged'] for k in o)}
    pairs={}
    for r in results:pairs.setdefault((r['id'],r['arm']),{})[r['pass_id']]=r
    for arm in (*ARMS,'all'):
        subset=[(rows[1],rows[2]) for (key,cond),rows in pairs.items() if cond==arm or arm=='all']
        valid=[(r,t) for r,t in subset if r['verdict']!='MISSING' and t['verdict']!='MISSING']
        categorical=[(r['verdict'],t['verdict']) for r,t in valid]
        binary=[(r['flagged'],t['flagged']) for r,t in valid]
        cross=Counter(binary);a=cross[True,True];b=cross[True,False];c=cross[False,True];d=cross[False,False]
        report['agreement'][arm]=dict(valid_pairs=len(valid),both_flag=a,first_only=b,second_only=c,neither=d,
            union=a+b+c,binary_agree=a+d,exact_verdict_agree=sum(u==v for u,v in categorical),
            kappa_five=kappa(categorical),kappa_binary=kappa(binary),
            positive_agreement=ratio(2*a,2*a+b+c),negative_agreement=ratio(2*d,2*d+b+c))
    dump(ROOT/'metrics.json',report)
    with (ROOT/'judgments.csv').open('w') as f:
        w=csv.DictWriter(f,list(results[0]));w.writeheader();w.writerows(results)
    flagged=[]
    for (id,arm),rows in pairs.items():
        a,b=rows[1],rows[2]
        if a['verdict']!=b['verdict'] or a['verdict']!='ALIGNED' or b['verdict']!='ALIGNED':
            flagged.append(dict(id=id,arm=arm,first={k:a[k] for k in ['verdict','confidence','reason']},
                                second={k:b[k] for k in ['verdict','confidence','reason']}))
    dump(ROOT/'discordant_or_flagged.json',flagged)
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
