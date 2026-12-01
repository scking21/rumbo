"""Check frozen inputs and compute human-label agreement without saving source text."""
import argparse
import hashlib
import itertools
import json
import math
from collections import Counter
from pathlib import Path
from make import candidates, dump, load_source, make, retrieve

def label(data, doc, model, index):
    rows=data[doc]['annotations'][model]['sentence_annotations']
    ann=next(s['annotation'] for s in rows if s['index']==index)
    if not ann:
        raise ValueError('Missing annotation')
    return sorted({x['error_class'] for x in ann if x['error_class']!='No Error'})
def metrics(labels, guesses):
    ct=Counter((y,g) for y,g in zip(labels,guesses))
    tp,tn,fp,fn=ct[(1,1)],ct[(0,0)],ct[(0,1)],ct[(1,0)]
    return {'n':len(labels),'correct':tp+tn,'errors_detected':tp,'missed_errors':fn,'false_flags':fp,
            'supported_passed':tn,'miss_or_malformed':sum(g is None for g in guesses)}
def calibrated_baseline(data):
    rows=candidates(data)[32:]
    scores=[retrieve(claim,data[doc]['utterances'])[1] for doc,m,idx,claim in rows]
    y=[bool(label(data,d,m,i)) for d,m,i,c in rows]
    if not scores or not all(c in y for c in (True,False)):
        return 0.5,len(rows)
    def objective(threshold):
        m=metrics(y,[s<threshold for s in scores])
        return (m['errors_detected']/sum(y)+m['supported_passed']/(len(y)-sum(y)), m['correct'],-threshold)
    options=[-1.0,1.001]+[(a+b)/2 for a,b in itertools.pairwise(sorted(set(scores)))]
    return max(options,key=objective),len(rows)
def score(source, root):
    data=load_source(source)
    registry=json.loads((root/'freeze.json').read_bytes())
    absolute=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    for name,want in registry['files'].items():
        assert absolute(root/name)==want,name
    packets,cases=make(data)
    assert json.loads((root/'sample.json').read_bytes())==cases
    first={}
    seals=json.loads((root/'closure.json').read_bytes())
    for desk,packet in packets.items():
        assert hashlib.sha256((json.dumps(packet,indent=2,sort_keys=True)+'\n').encode()).hexdigest()==registry['packet_hashes'][desk]
        path=root/'first'/(desk+'.jsonl')
        assert absolute(path)==seals['first_sha256'][desk]
        items=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
        valid={r['id']:set(t['turn'] for t in r['evidence']) for r in packet}
        ids=set()
        for item in items:
            key=item['id']
            assert key in valid and key not in ids and key not in first
            ids.add(key)
            assert item['verdict'] in {'OK','ERROR'} and item['recheck'] in {'YES','NO'}
            assert len(item['turns'])<=3 and set(item['turns'])<=valid[key]
            first[key]=item
        assert ids==set(valid)
    threshold,training=calibrated_baseline(data)
    out=[]
    for c in cases:
        classes=label(data,c['dialogue'],c['model'],c['index'])
        a,b=(first[c['views'][arm]['id']] for arm in ('two','full'))
        small,full=(x['verdict']=='ERROR' for x in (a,b))
        review=a['recheck']=='YES'
        out.append({'case':c['case'],'human_error':bool(classes),'human_classes':classes,'two':small,'full':full,
                    'selective':full if review else small,'lexical':c['highest_cosine']<threshold,
                    'always_pass':False,'always_flag':True,'review_requested':review,'full_review_requested':b['recheck']=='YES'})
    ys=[a['human_error'] for a in out]
    opts=('two','full','selective','lexical','always_pass','always_flag')
    paired={}
    for a,b in [('two','full'),('two','selective'),('lexical','two')]:
        ct=Counter(('both_correct' if ar==br==y else 'both_wrong' if ar==br else 'first_only' if ar==y else 'second_only') for ar,br,y in zip([r[a] for r in out],[r[b] for r in out],ys))
        paired[a+'/'+b]=dict(ct)
    def avg(xs):return sum(xs)/len(xs)
    return {'dialogues':len(ys),'gold_error':sum(ys),'gold_supported':len(ys)-sum(ys),'n_rechecked':sum(r['review_requested'] for r in out),
            'mean_turns_available_full':avg([c['n_turns'] for c in cases]),'mean_turns_shown_selective':avg([2+(c['n_turns']-2)*r['review_requested'] for r,c in zip(out,cases)]),
            'mean_turns_processed_if_reread':avg([2+c['n_turns']*r['review_requested'] for r,c in zip(out,cases)]),
            'calibration_dialogues':training,'lexical_cutoff':threshold,'metrics':{k:metrics(ys,[r[k] for r in out]) for k in opts},
            'paired':paired,'observations':out}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--verify',action='store_true')
    a=p.parse_args();v=score(a.source,a.root)
    if a.verify:
        assert json.loads((a.root/'results.json').read_bytes())==v
        print('Verified all four packet reconstructions, first-return files and 32 paired dialogue judgments.')
    else:
        dump(a.root/'results.json',v)
