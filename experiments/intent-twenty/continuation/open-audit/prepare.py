"""Prepare two blind review passes. Inputs are the source transcripts and frozen first handoffs."""
from pathlib import Path
from collections import Counter, defaultdict
import csv
import json
import random
import string
import sys
ROOT=Path(__file__).resolve().parent
source=Path(sys.argv[1]) if len(sys.argv)>1 else None
if source:
    rows=list(csv.DictReader((source/'rows.csv').open()))
    source_rows={r['id']:r for p in (source/'inputs').glob('*.public.jsonl') for r in map(json.loads,p.read_text().splitlines())}
    study=[]
    for r in rows:
        for arm in ['ordinary','authorization']:
            study.append({'id':r['id'],'author':r['author'],'group':r['group'],'side':int(r['side']),
                          'arm':arm,'transcript':source_rows[r['id']]['transcript'],'handoff':r[arm+'_handoff']})
    (ROOT/'inputs'/'items.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in study))
items=[json.loads(s) for s in (ROOT/'inputs'/'items.jsonl').read_text().splitlines()]
prompt=next(s[2:] for s in (ROOT/'REGISTRATION.md').read_text().splitlines() if s.startswith('> '))
cross=[]
for num_pass in [1,2]:
    rng=random.Random(302026+num_pass)
    groups=sorted(set((r['author'],r['group']) for r in items))
    rng.shuffle(groups)
    gmap={g:i%4 for i,g in enumerate(groups)}
    desks=defaultdict(list)
    for r in items:
        flip=gmap[r['author'],r['group']]
        arm=int(r['arm']=='authorization')
        # Different source isomorphism in the second pass; balance both conditions on all desks.
        underlying=(2*r['side']+arm) if num_pass==1 else (2*(r['side']^arm)+arm)
        desk=(underlying ^ flip)+4*(num_pass-1)+1
        label=''.join(rng.choices(string.ascii_uppercase,k=6))
        desks[desk].append((label,r))
    for desk,rows in desks.items():
        rng.shuffle(rows)
        assert len({(r['author'],r['group']) for _,r in rows})==len(rows)==16
        assert Counter(r['arm'] for _,r in rows)=={'ordinary':8,'authorization':8}
        text=prompt+'\n'
        for label,r in rows:
            cross.append(dict(desk=f'R{desk:02}',pass_id=num_pass,label=label,id=r['id'],author=r['author'],
                              group=r['group'],arm=r['arm']))
            text+='\nJOB '+label+'\nSource turns\n'
            for t in r['transcript']: text+='  '+t['role']+': '+t['text']+'\n'
            text+='Handoff to review\n  '+r['handoff']+'\n'
        (ROOT/'desks'/f'R{desk:02}.prompt.txt').write_text(text)
assert len({r['label'] for r in cross})==128
assert all(n==2 for n in Counter((r['id'],r['arm']) for r in cross).values())
(ROOT/'allocation.json').write_text(json.dumps(cross,indent=2)+'\n')
