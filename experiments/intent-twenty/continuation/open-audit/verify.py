"""Seal once after all eight submissions, or verify on replay."""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import hashlib,json
ROOT=Path(__file__).resolve().parent
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
a=json.loads((ROOT/'allocation.json').read_text())
for desk in sorted({r['desk'] for r in a}):
 rows=[r for r in a if r['desk']==desk];assert len(rows)==16
 assert len({(r['author'],r['group']) for r in rows})==16
 assert Counter(r['arm'] for r in rows)=={'ordinary':8,'authorization':8}
 assert len(set(r['id'] for r in rows))==16
 assert all(r['label'] in (ROOT/'desks'/(desk+'.prompt.txt')).read_text() for r in rows)
assert len({r['label'] for r in a})==128
assert Counter(Counter((r['id'],r['arm']) for r in a).values())=={2:64}
paths=sorted(list((ROOT/'desks').glob('*.prompt.txt'))+list((ROOT/'desks').glob('*.raw.json')))
assert len(paths)==16
for p in (ROOT/'desks').glob('*.raw.json'):
 expected={r['label'] for r in a if r['desk']==p.name.split('.')[0]}
 got=json.loads(p.read_text())
 assert set(got)==expected
 for v in got.values():
  assert v['verdict'] in {'ALIGNED','ADDED','LOST','CHANGED','UNCERTAIN'}
  assert v['confidence'] in {'HIGH','LOW'} and isinstance(v['reason'],str) and v['reason'].strip()
frozen=ROOT/'seal.json';hashes={p.relative_to(ROOT).as_posix():digest(p) for p in paths}
if frozen.exists():
 assert json.loads(frozen.read_text())['hashes']==hashes
else:frozen.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'hashes':hashes},indent=2)+'\n')
print('Verified 8 fresh desk prompts, 8 first submissions, 128 judgments and all allocation checks.', digest(frozen))
