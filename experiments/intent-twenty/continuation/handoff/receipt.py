"""Append transport receipts (no payload reads)."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('stage');ap.add_argument('desk')
args=ap.parse_args()
p=ROOT/args.stage/(args.desk+'.raw.json')
out=ROOT/'receipts.jsonl'
existing=out.read_text().splitlines() if out.exists() else []
if not any(json.loads(x)['desk']==args.desk for x in existing):
    row=dict(stage=args.stage,desk=args.desk,session='/root/handoff_compression_30/'+args.desk.lower(),fork_turns='none',
             receipt_utc=datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat(),
             size=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    with out.open('a') as f:f.write(json.dumps(row)+'\n')
    print(row['desk'],row['receipt_utc'],row['sha256'])
