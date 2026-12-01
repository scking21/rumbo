"""Compare the independent reference solution to every original author key."""
from pathlib import Path
import json
B=Path(__file__).resolve().parent
a=json.loads((B/'answers.json').read_text())
keys={p.name:json.loads((p/'key.json').read_text()) for p in (B.parent/'rendered').iterdir() if p.is_dir()}
assert len(a)==len(keys)==12 and {r['case'] for r in a}==set(keys)
for row in a:
    k=keys[row['case']]
    assert all(row[f]==k[f] for f in ['action','target_item'])
    assert all(sorted(row[f])==sorted(k[f]) for f in ['ids','completed'])
print('12/12 independent reference decisions, job sets and primary source IDs agree.')
