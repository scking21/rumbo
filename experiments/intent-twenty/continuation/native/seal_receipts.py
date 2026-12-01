"""Record all eight receipt hashes before unmasking. Do not overwrite the seal."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument("collection",type=Path)
p.add_argument("--missing",action="append",default=[])
args=p.parse_args()
coll=args.collection
desks=json.loads((coll/"desks.json").read_text())
assert set(args.missing)<=set(desks)
hashes={}
for desk in sorted(desks):
    path=coll/"receipts"/f"{desk}.jsonl"
    if desk in args.missing:
        assert not path.exists(),desk
        hashes[path.name]=None
    else:
        hashes[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
now=datetime.now(timezone.utc).isoformat()
seal={"sealed_utc":now,"receipt_hashes":hashes}
with (coll/"receipts-sealed.json").open("x") as out:
    out.write(json.dumps(seal,indent=2)+"\n")
print(json.dumps(seal))
