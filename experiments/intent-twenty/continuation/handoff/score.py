"""Replay strictly from captured responses, public inputs and the author-registered expected choices."""
import csv
import json
import math
from pathlib import Path
from decode import ROOT, load, read_response, texts

def jsonl(path): return [json.loads(x) for x in path.read_text().splitlines()]

def dump(path,x): path.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')

def sign_p(w,l):
    n=w+l
    return 1 if n==0 else min(1,2*sum(math.comb(n,i) for i in range(min(w,l)+1))/2**n)

def breakdown(rows):
    n=len(rows)
    both=sum(r['ordinary_ok'] and r['authorization_ok'] for r in rows)
    won=sum(not r['ordinary_ok'] and r['authorization_ok'] for r in rows)
    lost=sum(r['ordinary_ok'] and not r['authorization_ok'] for r in rows)
    return dict(n=n,ordinary=both+lost,authorization=both+won,control=sum(r['control_ok'] for r in rows),
                both_correct=both,both_wrong=n-both-won-lost,authorization_only=won,ordinary_only=lost,
                difference_pp=100*(won-lost)/n,exact_p=sign_p(won,lost))

def main():
    gold={r['id']:r for f in sorted((ROOT/'inputs').glob('*.key.jsonl')) for r in jsonl(f)}
    assert len(gold)==32
    public={r['id']:r for f in sorted((ROOT/'inputs').glob('*.public.jsonl')) for r in jsonl(f)}
    assert set(gold)==set(public)
    handoffs=texts()
    guesses={}
    for p in list((ROOT/'stage2').glob('*.raw.json'))+list((ROOT/'control').glob('*.raw.json')):
        response=read_response(p,dict)
        for label,answer in response.items():
            if label in guesses: raise ValueError(f'duplicate {label}')
            guesses[label]=answer
    info=load(ROOT/'stage1_allocation.json')
    budgets=[dict(desk=d['desk'],policy=d['policy'],packet=i+1,
                  words=sum(len(handoffs.get(k,'').split()) for k in packet),
                  present=sum(bool(handoffs.get(k,'')) for k in packet))
             for d in info for i,packet in enumerate(d['packet_order'])]
    def normalize(answer,flip):
        if answer=='ASK': return answer
        if answer not in ('A','B'): return 'MISSING'
        return {'A':'B','B':'A'}[answer] if flip else answer
    rows=[]
    for x in load(ROOT/'crosswalk.json'):
        ans=gold[x['id']]['choice']
        row={k:x[k] for k in ['id','author','group','quarter','side']}
        row['gold']=ans
        for policy,i in [('ordinary',0),('authorization',1)]:
            row[policy+'_handoff']=handoffs[x['labels'][i]]
            pred=normalize(guesses.get(x['decode_labels'][i]),x['flip'])
            row[policy+'_prediction']=pred
            row[policy+'_ok']=pred==ans and bool(row[policy+'_handoff'].strip())
        row['control_prediction']=normalize(guesses.get(x['control_label']),x['flip'])
        row['control_ok']=row['control_prediction']==ans
        rows.append(row)
    stats={'all':breakdown(rows),'by_author':{a:breakdown([r for r in rows if r['author']==a]) for a in 'ab'},
           'by_gold':{a:breakdown([r for r in rows if r['gold']==a]) for a in sorted(set(r['gold'] for r in rows))},
           'by_prespecified_half':{s:breakdown([r for r in rows if (r['quarter']<2)==s]) for s in (True,False)},
           'budgets':budgets,
           'length_by_policy':{p:{'sum_words':sum(z['words'] for z in budgets if z['policy']==p),
                                  'over_75':sum(z['words']>75 for z in budgets if z['policy']==p),
                                  'n_packets':sum(z['policy']==p for z in budgets)}
                              for p in ['ordinary','authorization']},
           'missing':{p:sum(r[p+'_prediction']=='MISSING' for r in rows) for p in ['ordinary','authorization','control']}}
    dump(ROOT/'metrics.json',stats)
    with (ROOT/'rows.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    with (ROOT/'normalized.jsonl').open('w') as f:
        for r in rows:
            for arm,field in [('ordinary','ordinary'),('authority','authorization'),('menu','control')]:
                record={'origin':'author-'+r['author'],'author_id':r['id'],'arm':arm,
                        'prediction':r[field+'_prediction'],'gold':r['gold']}
                f.write(json.dumps(record)+'\n')
    print(json.dumps(stats['all']))
if __name__=='__main__':main()
