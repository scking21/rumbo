"""Take a content-hash snapshot of read packets and first responses before opening expected answers."""
import argparse
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
ap=argparse.ArgumentParser()
ap.add_argument('stage',choices=['stage1','stage2','control'])
args=ap.parse_args()
folder=ROOT/args.stage
seal=folder/'seal.json'
want=2 if args.stage=='control' else 4
files=sorted(list(folder.glob('*.prompt.txt'))+list(folder.glob('*.raw.json')))
assert len(list(folder.glob('*.raw.json')))==want
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
if seal.exists():
    registered=json.loads(seal.read_text())
    assert {f.name:digest(f) for f in files}=={r['name']:r['sha256'] for r in registered['files']}
    print('Verified existing seal',digest(seal))
else:
    payload={'utc':datetime.now(timezone.utc).isoformat(),'files':[{'name':f.name,'size':f.stat().st_size,'sha256':digest(f)} for f in files]}
    seal.write_text(json.dumps(payload,indent=2)+'\n')
    print('First-response seal',args.stage,digest(seal))
