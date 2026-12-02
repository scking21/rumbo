"""Prepare blinded prompts. Run within the artifact directory."""
from pathlib import Path
from collections import defaultdict
import itertools
import json
import random
import shutil
import string
import sys

ROOT = Path(__file__).resolve().parent
rng = random.Random(30122026)
def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]
def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
def newlabel():
    return ''.join(rng.choices(string.ascii_uppercase, k=5))
prereg=(ROOT/'PREREG.md').read_text()
prompts=[p[2:] for p in prereg.splitlines() if p.startswith('> ')]
assert len(prompts)==4
policies=['ordinary','authorization']
src=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'inputs'
inputs=ROOT/'inputs'
inputs.mkdir(exist_ok=True)
banks=[]
for bank in 'ab':
    source=src/f'author-{bank}'/'public.jsonl' if src != inputs else inputs/f'author-{bank}.public.jsonl'
    target=inputs/f'author-{bank}.public.jsonl'
    if source.resolve()!=target.resolve():shutil.copyfile(source,target)
    groups=defaultdict(list)
    for row in read_rows(target): groups[row['group']].append(row)
    assert len(groups)==8 and all(len(v)==2 for v in groups.values())
    groupnames=sorted(groups)
    ordered=[]
    for name in groupnames:
        pair=sorted(groups[name],key=lambda r:r['id'])
        rng.shuffle(pair)
        ordered.append(pair)
    banks.append(ordered)
cross=[]
# Even group indices fill the first two paired packets for each layer.
for side in range(2):
    for quarter, indices in enumerate(((0,2),(4,6),(1,3),(5,7))):
        members=[]
        for bank,groups in zip('ab',banks):
            for index in indices:
                row=groups[index][side]
                members.append(dict(id=row['id'],author=bank,group=row['group'],side=side,
                                    quarter=quarter,group_index=index,flip=rng.choice([True,False])))
        rng.shuffle(members)
        for m in members:
            m['labels']=[newlabel(),newlabel()]
            m['decode_labels']=[newlabel(),newlabel()]
            m['control_label']=newlabel()
        cross+=members
allrows={r['id']:r for groups in banks for pair in groups for r in pair}
write_json(ROOT/'crosswalk.json',cross)
desk_info=[]
for source_side in range(2):
    for policy in range(2):
        # Alternating condition ordering across fresh desks.
        ix=1+2*source_side+(policy^source_side)
        name=f'S{ix:02}'
        text=prompts[0]+'\n'+prompts[policy+1]+'\n\nYou have four separate packets. Apply the instructions to each packet independently. Return an array of four JSON objects in packet order.\n'
        packet_order=[]
        for q in range(4):
            part=[r for r in cross if (r['side'],r['quarter'])==(source_side,q)]
            packet_order.append([r['labels'][policy] for r in part])
            text+=f'\nPacket {q+1}\n'
            for r in part:
                text+='\n'+r['labels'][policy]+'\n'
                for turn in allrows[r['id']]['transcript']:
                    text+=turn['role']+': '+turn['text']+'\n'
        (ROOT/'stage1'/f'{name}.prompt.txt').write_text(text)
        desk_info.append(dict(stage=1,desk=name,policy=policies[policy],side=source_side,packet_order=packet_order))
write_json(ROOT/'stage1_allocation.json',desk_info)
# Decoder desks mix both conditions. The two occurrences of a source always land on different desks.
for side in range(2):
    chosen=[x for x in cross if x['side']==side]
    for parity in range(2):
        name='D%02d'%(1+side*2+parity)
        menu=[]
        for r in chosen:
            cond=(r['quarter']+r['group_index']+parity)%2
            acts=allrows[r['id']]['actions'][::-1] if r['flip'] else allrows[r['id']]['actions']
            menu.append(dict(id=r['id'],label=r['decode_labels'][cond],source=r['labels'][cond],a=acts[0],b=acts[1]))
        rng.shuffle(menu)
        write_json(ROOT/'stage2'/f'{name}.allocation.json',menu)
    name='C%02d'%(1+side)
    rng.shuffle(chosen)
    text=prompts[3]+' No handoff is available for these jobs.\n'
    for r in chosen:
        acts=allrows[r['id']]['actions'][::-1] if r['flip'] else allrows[r['id']]['actions']
        text+='\n'+r['control_label']+'\nA: '+acts[0]+'\nB: '+acts[1]+'\n'
    (ROOT/'control'/f'{name}.prompt.txt').write_text(text)
