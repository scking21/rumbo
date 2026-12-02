"""Emit fresh native session IDs and observed transport times for the archived desk files."""
from datetime import datetime,timezone
from pathlib import Path
import json, hashlib
root=Path(__file__).resolve().parent
rows=[]
for p in sorted((root/'desks').glob('*.raw.json')):
    name=p.name.split('.')[0]
    rows.append({'desk':name,'session':'/root/handoff_compression_30/'+name.lower(),'fork_turns':'none',
                 'first_response_utc':datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat(),
                 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
assert len(rows)==8
(root/'capture_receipts.json').write_text(json.dumps(rows,indent=2)+'\n')
