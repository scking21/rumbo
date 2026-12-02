"""Self-check recorded assignment balance, fresh-context pairing, hidden query coverage, and first-output replay."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

base=Path(__file__).resolve().parent
def load(p):
    return json.loads((base/p).read_text())
design=load('frozen/design.json')['assignments']
key=load('frozen/key.json')
for role in ('E1','E2','D1','D2'):
    inp=load(f'packets/{role}.json')
    raw=load(f'raw/{role}.json')
    assert list(raw)==[i['id'] for i in inp] and len(raw)==8 and set(raw)==set(design)
    budgets=Counter()
    for i in inp:
        cid=i['id']
        encoder=role if role.startswith('E') else design[cid][role]
        cap=design[cid][encoder]
        budgets[cap]+=1
        if role.startswith('E'):
            assert set(i)=={'id','request','title','notes'}
        else:
            assert set(i)=={'id','request','handoff','questions'}
            assert i['handoff']==load(f'raw/{encoder}.json')[cid]
            assert i['questions']==[q['question'] for q in key[cid] if q['queried']]
            assert len(raw[cid])==4
    assert budgets=={35:4,85:4}
for cid,m in design.items():
    assert {m['E1'],m['E2']}=={35,85} and {m['D1'],m['D2']}=={'E1','E2'}
    assert len(key[cid])==8 and sum(q['queried'] for q in key[cid])==4
assert set(Counter(r['field'] for case in key.values() for r in case if r['queried']).values())=={4}
with (base/'results/items.csv').open() as f:
    assert len(list(csv.DictReader(f)))==64
print("Validated 16 original handoffs, 16 four-answer reader records, paired assignment and per-field probe counts.")
if (base/'summary-capacity.zip').exists():
    with ZipFile(base/'summary-capacity.zip') as z:
        assert z.testzip() is None
        for line in z.read('MANIFEST.sha256').decode().splitlines():
            digest,name=line.split(maxsplit=1)
            assert hashlib.sha256(z.read(name)).hexdigest()==digest
    print("Archive checksums and ZIP integrity validated.")
