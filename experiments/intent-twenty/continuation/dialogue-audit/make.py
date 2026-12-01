"""Reconstruct the blinded packets. Upstream text stays in the private output directory."""
import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

PIN = "fdec07df7ed239360c1f7d4b69f67c5289a335d0"
SOURCE_HASH = "e4b63635483d9e9c6c9474940ad16d09a1f8d0b478ab165dc4380846414eb6b0"
SOURCE_URL = f"https://raw.githubusercontent.com/731935354/Dia-Sum-Fact/{PIN}/annotations.json"
def h(text):
    return hashlib.sha256(text.encode()).hexdigest()
def tokens(s):
    return re.findall(r"[a-z0-9]+", s.lower())
def load_source(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_HASH:
        raise ValueError("Unexpected upstream bytes")
    return json.loads(raw)
def candidates(data):
    unique = {}
    for doc, v in sorted(data.items()):
        turns = v['utterances']
        if v['dataset_name'] != 'SAMSum' or not 4 <= len(turns) <= 30 or sum(len(t.split()) for t in turns) > 550:
            continue
        signature = h(' '.join(' '.join(turns).casefold().split()))
        if signature in unique:
            continue
        rows = [(doc, m, s['index'], s['sentence']) for m, a in v['annotations'].items()
                for s in a['sentence_annotations'] if len(s['sentence'].split()) >= 3]
        if rows:
            unique[signature] = min(rows, key=lambda r:h(f'rumbo-canonical-v1/{doc}/{r[1]}/{r[2]}'))
    return sorted(unique.values(), key=lambda r:h(f'rumbo-draw-v1/{r[0]}/{r[1]}/{r[2]}'))
def retrieve(claim, turns):
    counts = [Counter(tokens(t)) for t in turns]
    df = Counter(w for row in counts for w in row)
    n = len(turns)
    def vector(words):
        return {w:(1+math.log(v))*(math.log((n+1)/(df[w]+1))+1) for w,v in words.items()}
    def norm(v):
        return math.sqrt(sum(x*x for x in v.values()))
    q = vector(Counter(tokens(claim)))
    qn = norm(q)
    def score(i):
        v = vector(counts[i])
        return sum(x*v.get(w,0) for w,x in q.items())/(qn*norm(v) or 1)
    scores=[score(i) for i in range(n)]
    chosen=sorted(sorted(range(n),key=lambda i:(-scores[i],i))[:2])
    return chosen,max(scores)
def make(data):
    selected = candidates(data)[:32]
    if len(selected)!=32:
        raise ValueError("Fewer eligible distinct dialogues than registered")
    desks={f'desk-{i}':[] for i in range(4)}
    keys=[]
    for i,(doc,model,index,claim) in enumerate(selected):
        turns=data[doc]['utterances']
        chosen, sim=retrieve(claim,turns)
        case=f'v{i+1:02d}'
        refs={}
        for arm,slot,keep in [('full',i%4,list(range(len(turns)))),('two',(i+1)%4,chosen)]:
            nonce='r'+h(f'opaque-diasum-{case}-{arm}')[:10]
            refs[arm]={'id':nonce,'desk':f'desk-{slot}','turn_ids':[j+1 for j in keep]}
            desks[f'desk-{slot}'].append({'id':nonce,'summary_sentence':claim,'evidence':[{'turn':j+1,'text':turns[j]} for j in keep]})
        keys.append({'case':case,'dialogue':doc,'model':model,'index':index,'highest_cosine':sim,
                     'n_turns':len(turns),'views':refs})
    for v in desks.values():
        v.sort(key=lambda r:h('diasum-order-'+r['id']))
    return desks, keys
def dump(p,v):
    p.write_text(json.dumps(v,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('upstream',type=Path);p.add_argument('private_output',type=Path);p.add_argument('public_index',type=Path)
    a=p.parse_args();d,idx=make(load_source(a.upstream));a.private_output.mkdir(exist_ok=True,parents=True)
    for name,rows in d.items():
        dump(a.private_output/(name+'.json'),rows)
    dump(a.public_index,idx)
