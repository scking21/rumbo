"""Rebuild every generated and author-keyed citation outcome from the frozen reader."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

SOURCE='f17eeaa9103de56b0d96bd8ccb68e4f142c7cb891df2366e9f7ac141be1e8753'
SEED=17_601_350_400
BLOCKS=120
SIZE=240
POLICIES=('recent','unrestricted_index','scoped_index')
def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()

def score(items,read_choice):
    counters={p:Counter() for p in POLICIES}
    groups={}
    paired=Counter()
    failures=[]
    for identity,group,view,gold,sources in items:
        decisions={}
        classes={}
        for policy in POLICIES:
            try:
                answer=read_choice(view,policy)
                action,refs=answer.action,tuple(answer.sources)
            except (TypeError,AttributeError,IndexError,ValueError) as exc:
                action,refs='ERROR/'+type(exc).__name__,()
            decisions[policy]={'action':action,'sources':list(refs)}
            is_right=action==gold
            exact=is_right and tuple(sorted(sources))==tuple(sorted(refs))
            classes[policy]=is_right
            m={'cases':1,'correct':is_right,'answerable':int(gold!='ASK'),
               'exact_sources_on_answerable':int(gold!='ASK' and exact),
               'unsupported':int(action not in (gold,'ASK') and not action.startswith('ERROR/')),
               'unnecessary_question':int(action=='ASK' and gold!='ASK'),'error':int(action.startswith('ERROR/'))}
            counters[policy].update(m)
            group_counts=groups.setdefault(group,{p:Counter() for p in POLICIES})
            group_counts[policy].update(m)
        a,b=classes['recent'],classes['scoped_index']
        paired['both_correct' if a and b else 'old_only' if a else 'repair_only' if b else 'both_wrong']+=1
        if any(v['action']!=gold or sorted(v['sources'])!=sorted(sources) for v in decisions.values()):
            failures.append({'id':identity,'group':group,'gold':gold,'sources':list(sources),'decisions':decisions})
    return {'policies':counters,'by_group':groups,'paired_recent_to_repair':paired,'failures':failures}

def main():
    here=Path(__file__).resolve().parent
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('generated','independent'))
    p.add_argument('--source',type=Path,default=here/'../source-attribution/experiment.py')
    p.add_argument('--holdout',type=Path,default=here/'holdout')
    args=p.parse_args()
    if hashlib.sha256(args.source.read_bytes()).hexdigest()!=SOURCE:
        raise ValueError('Frozen source hash mismatch')
    sys.path.insert(0,str(args.source.resolve().parent))
    from candidate import read_choice
    from experiment import make_case,oracle,View,Note
    def generated():
        for block in range(BLOCKS):
            seed=SEED+SIZE*block
            for index in range(SIZE):
                family,view,records,current=make_case(seed,index)
                gold=oracle(view,records,current)
                yield (seed,index),family,view,gold.action,gold.sources
    def hand():
        raw=json.loads((args.holdout/'cases.json').read_bytes())
        keys=json.loads((args.holdout/'gold.json').read_bytes())
        gold={k['id']:k for k in keys}
        if len(raw)!=len(gold) or len(keys)!=len(gold) or {r['id'] for r in raw}!=set(gold):
            raise ValueError('Duplicate or missing author IDs')
        for row in raw:
            key=gold[row['id']]
            project=row['project']
            history=tuple(Note(**n) for n in row['notes'])
            projects=tuple(sorted({project,*(note.project for note in history)}))
            view=View(row['requester'],row['today'],projects,project,'draft',row['request'],(),history)
            yield row['id'],key['group'],view,key['expected'],key['sources']
    result=score(generated() if args.mode=='generated' else hand(),read_choice)
    if args.mode=='generated':
        if len(result['by_group'])!=12 or any(v['recent']['cases']!=BLOCKS*SIZE//12 for v in result['by_group'].values()):
            raise ValueError('Unbalanced generated families')
    print(canonical(result).decode())
if __name__=='__main__': main()
