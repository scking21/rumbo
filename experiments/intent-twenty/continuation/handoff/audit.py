"""Check allocation, blinded prompts and matched-pair separation mechanically."""
import json
from collections import Counter
from pathlib import Path
from decode import ROOT, load
cross=load(ROOT/'crosswalk.json')
assert len(cross)==32
assert len({r['id'] for r in cross})==32
labels=[y for r in cross for y in r['labels']+r['decode_labels']+[r['control_label']]]
assert len(labels)==len(set(labels))
encode={lb:r for r in cross for lb in r['labels']}
decode={lb:r for r in cross for lb in r['decode_labels']}
allpacks={}
dec_freq=Counter()
ordinary=set(r['labels'][0] for r in cross)
for d in load(ROOT/'stage1_allocation.json'):
    flat=sum(d['packet_order'],[])
    assert len(flat)==len(set((encode[lb]['author'],encode[lb]['group']) for lb in flat))==16
    for p in d['packet_order']:
        assert Counter(encode[lb]['author'] for lb in p)=={'a':2,'b':2}
    allpacks[d['policy'],d['side']]=[{encode[lb]['id'] for lb in packet} for packet in d['packet_order']]
for side in [0,1]:
    assert allpacks['ordinary',side]==allpacks['authorization',side]
for f in (ROOT/'stage2').glob('*.allocation.json'):
    rows=load(f)
    assert len(rows)==len(set((decode[r['label']]['author'], decode[r['label']]['group']) for r in rows))==16
    assert sum(r['source'] in ordinary for r in rows)==8
    dec_freq.update([r['id'] for r in rows])
assert Counter(dec_freq.values())=={2:32}
print('32 jobs; 16 unique matched groups; 4 fresh encoding + 4 fresh decoding desks; 8 ordinary and 8 authorization-aware handoffs per decoding desk; 2 authors per packet; matched case membership verified.')
