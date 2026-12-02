"""Score frozen first-pass rewrite pairs after a blind semantic gate; no LLM calls."""
import collections
import hashlib
import json
import pathlib
import re
import sys

from policies import names,evaluate
from scenarios import FAMILIES,case

ROOT=pathlib.Path(__file__).resolve().parent
def load(name):return json.loads((ROOT/name).read_text())
def digest(name):return hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
def write(name,data):return (ROOT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def classify(pred,gold):
    if pred==gold:return 'correct'
    if pred=='ASK':return 'overclarification'
    if pred!='KEEP':return 'harmful_action'
    return 'missed_clarification' if gold=='ASK' else 'missed_edit'
def tags(turns):
    return [t.partition(']')[0] for t in turns]
def score():
    proto=load('preregister.json')
    parent=load('parent-freeze.json')
    for f in ('scenarios.py','policies.py'):
        if digest(f)!=parent['source_sha256'][f]:raise ValueError(f'frozen code hash differs: {f}')
    if digest('parent-freeze.json')!=proto['frozen_manifest_sha256']:raise ValueError('wrong parent freeze')
    sealed=load('sealed-firsts.json')
    for f,expected in sealed['sha256'].items():
        if digest(f)!=expected:raise ValueError(f'first-pass artifact changed: {f}')
    originals=load('blind-input.json')
    zips=load('rewrites.json')
    judges=load('judgments.json')
    if not len(originals)==len(zips)==len(judges)==len(FAMILIES):raise ValueError('wrong n')
    records=[]
    for i,(orig,alt,j) in enumerate(zip(originals,zips,judges)):
        if not orig['id']==alt['id']==j['id']==f'W{i+1:02}':raise ValueError('unordered id')
        status=j['verdict']
        if status not in ('equivalent','changed','uncertain'):raise ValueError(f'unknown verdict {status}')
        seed=proto['seed_base']+i
        target,turns,gold=case(seed,FAMILIES[i])
        if orig['target']!=target or orig['original']!=turns:raise ValueError('original differs from regenerated case')
        rewrite=alt['rewrite']
        p=dict(zip(names,evaluate(target,turns)))
        q=dict(zip(names,evaluate(target,rewrite)))
        records.append(dict(id=orig['id'],seed=seed,family=FAMILIES[i],target=target,gold=gold,
             judgment=status,reason=j['reason'],preserved_scope_sequence=tags(turns)==tags(rewrite),
             unchanged_turns=sum(a==b for a,b in zip(turns,rewrite)),original=turns,rewrite=rewrite,
             original_predictions=p,rewrite_predictions=q))
    metrics={}
    for status in ('equivalent','changed','uncertain','all'):
        rs=[r for r in records if status=='all' or r['judgment']==status]
        metrics[status]={'cases':len(rs),'policies':{}}
        for p in names:
            original=collections.Counter()
            rewritten=collections.Counter()
            paired=collections.Counter()
            against_candidate=collections.Counter()
            for r in rs:
                a=classify(r['original_predictions'][p],r['gold'])
                b=classify(r['rewrite_predictions'][p],r['gold'])
                c=classify(r['rewrite_predictions']['candidate'],r['gold'])
                original[a]+=1
                rewritten[b]+=1
                paired['both_correct' if a==b=='correct' else 'lost' if a=='correct' else 'gained' if b=='correct' else 'both_wrong']+=1
                against_candidate['both_correct' if c==b=='correct' else 'candidate_only' if c=='correct' else 'other_only' if b=='correct' else 'both_wrong']+=1
            metrics[status]['policies'][p]=dict(original=dict(original),rewritten=dict(rewritten),
                  paired=dict(paired),on_rewrites_against_candidate=dict(against_candidate))
    return records,metrics
if __name__=='__main__':
    rec,met=score()
    if '--verify' in sys.argv:
        if rec!=load('scored-pairs.json') or met!=load('scores.json'):raise ValueError('published decisions differ')
        print(f'{len(rec)} original/rewrite pairs matched every published prediction and metric; first-pass seals verified.')
    else:
        write('scored-pairs.json',rec)
        write('scores.json',met)
