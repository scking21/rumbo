"""Verify first native decisions and score the preregistered split-form crossover."""
import collections
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
def load(f):return json.loads((ROOT/f).read_text())
def sha(f):return hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
def classify(g,p):
    if g==p:return 'correct'
    if p=='ASK':return 'overclarification'
    if p!='KEEP':return 'harmful_action'
    return 'missed_clarification' if g=='ASK' else 'missed_edit'
def pair(a,b):
    return 'both_correct' if a and b else 'original_only' if a else 'rewrite_only' if b else 'both_wrong'
def run():
    plan=load('preregister.json')
    if sha('parent-MANIFEST.sha256')!=plan['frozen_wording_manifest']:raise ValueError('parent manifest differs')
    parent_hashes={l.split(None,1)[1].strip():l.split(None,1)[0] for l in (ROOT/'parent-MANIFEST.sha256').read_text().splitlines()}
    if sha('parent-scored-pairs.json')!=parent_hashes['scored-pairs.json']:raise ValueError('reference differs')
    first=load('sealed-firsts.json')
    for f,h in first['sealed_sha256'].items():
        if sha(f)!=h:raise ValueError(f'first material changed: {f}')
    gold={x['id']:x for x in load('parent-scored-pairs.json')}
    mapping={(a['desk'],a['key']):a for a in plan['assignments']}
    results={}
    for desk in ('A','B'):
        pf=f'desk-{desk}.json'
        if sha(pf)!=plan['input_hashes'][pf]:raise ValueError('issued packet changed')
        q=load(pf)['cases'];ans=load(f'first-{desk}.json')
        if len(q)!=24 or [a['key'] for a in q]!=[a['key'] for a in ans]:raise ValueError('returned key order differs')
        for x,a in zip(q,ans):
            spec=mapping[desk,x['key']]
            ident=spec['id'];kind=spec['form'];r=gold[ident]
            if r[kind]!=x['turns'] or r['target']!=x['target']:raise ValueError('text differs')
            if a['action'] not in ('amber','birch','coral','denim','elm','flax','KEEP','ASK'):raise ValueError('response outside vocabulary')
            results[ident,kind]=dict(desk=desk,key=x['key'],action=a['action'],reason=a['reason'])
    records=[]
    for ident,r in gold.items():
        orig=results[ident,'original'];rw=results[ident,'rewrite']
        if orig['desk']==rw['desk']:raise ValueError('reader saw both forms')
        records.append(dict(id=ident,family=r['family'],gold=r['gold'],judgment=r['judgment'],
            original=orig,rewrite=rw,original_frozen_candidate=r['original_predictions']['candidate'],
            rewrite_frozen_candidate=r['rewrite_predictions']['candidate']))
    overall={}
    for stratum in ('equivalent','uncertain','changed','all'):
        subs=[r for r in records if stratum=='all' or r['judgment']==stratum]
        o=collections.Counter();w=collections.Counter();p=collections.Counter();b=collections.Counter()
        for r in subs:
            oo=classify(r['gold'],r['original']['action']);ww=classify(r['gold'],r['rewrite']['action'])
            o[oo]+=1;w[ww]+=1;p[pair(oo=='correct',ww=='correct')]+=1
            pred=r['rewrite_frozen_candidate']
            b['both_correct' if ww=='correct' and pred==r['gold'] else 'reader_only' if ww=='correct' else 'candidate_only' if pred==r['gold'] else 'both_wrong']+=1
        overall[stratum]=dict(n=len(subs),original=dict(o),rewrite=dict(w),paired=dict(p),rewrite_against_frozen_candidate=dict(b))
    desks={}
    for d in ('A','B'):
        desks[d]={}
        for k in ('original','rewrite'):
            x=[r for r in records if r[k]['desk']==d]
            assert len(x)==12
            desks[d][k]=dict(n=len(x),correct=sum(r[k]['action']==r['gold'] for r in x),
                       equivalent_n=sum(r['judgment']=='equivalent' for r in x),
                       equivalent_correct=sum(r[k]['action']==r['gold'] and r['judgment']=='equivalent' for r in x))
    return dict(strata=overall,desks=desks),records
if __name__=='__main__':
    metrics,rows=run()
    if '--verify' in sys.argv:
        assert load('scores.json')==metrics and load('scored-pairs.json')==rows
        print('48 first decisions and 24 pair assignments verified, with original/rewrite scores reproduced across all semantic strata.')
    else:
        for name,obj in [('scores.json',metrics),('scored-pairs.json',rows)]:
            (ROOT/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
