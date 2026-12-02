"""Close raw receipts before access to labels; expose only allowed output fields."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument("private",type=Path)
parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parent)
args=parser.parse_args()
root=args.root
index=json.loads((root/"sample.json").read_bytes())
desks=sorted({v["desk"] for v in index.values()})
assert len(desks)==4
now=datetime.now(timezone.utc).isoformat()
seal={"sealed_utc":now,"first_sha256":{},"public_sha256":{},"sanitization":{}}
for desk in desks:
    source=args.private/(desk+".jsonl")
    raw=source.read_bytes()
    seal["first_sha256"][desk]=hashlib.sha256(raw).hexdigest()
    allowed=[]
    all_safe=True
    for line in raw.splitlines():
        val=None
        try:
            val=json.loads(line)
            assert (isinstance(val,dict) and set(val)=={"id","verdict","turns"} and val["id"] in index
                    and index[val["id"]]["desk"]==desk and val["verdict"] in ("OK","ERROR")
                    and isinstance(val["turns"],list) and all(type(n) is int for n in val["turns"]))
            allowed.append(val)
        except (ValueError,AssertionError,TypeError):
            all_safe=False
            # Unknown text never enters the public artifact. Preserve a known ID
            # when possible so a malformed duplicate can still invalidate a case.
            if isinstance(val,dict):
                rid=val.get("id")
                if isinstance(rid,str) and rid in index and index[rid]["desk"]==desk:
                    allowed.append({"id":rid,"verdict":None,"turns":[]})
    exported=raw if all_safe else "".join(json.dumps(v)+"\n" for v in allowed).encode()
    publication=root/"first"/(desk+".jsonl")
    with publication.open("xb") as stream:
        stream.write(exported)
    os.chmod(publication,0o444)
    seal["public_sha256"][desk]=hashlib.sha256(exported).hexdigest()
    seal["sanitization"][desk]="verbatim" if all_safe else "allowed fields only; raw hash retained"
tmp=root/"closure.tmp"
tmp.write_text(json.dumps(seal,indent=2)+"\n")
os.replace(tmp,root/"closure.json")
print(json.dumps(seal))
