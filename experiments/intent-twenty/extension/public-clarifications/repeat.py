#!/usr/bin/env python3
"""Reorder private packets for the independently read post-hoc sensitivity run."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import string
import subprocess
import sys

def dump(path,obj):
    path.write_text(json.dumps(obj,sort_keys=True,indent=2)+"\n")

def build(source,out):
    out.mkdir(exist_ok=True,parents=True)
    key={}
    for seat in range(4):
        packet=[]
        for r in json.loads((source/f"packet-{seat}.json").read_text()):
            old=list(r["options"])
            new=dict(zip(old,reversed(old)))
            uid=sha256(("Qulac/Rumbo/reverse/v1/"+r["id"]).encode()).hexdigest()[:12]
            packet.append(r | {"id":uid,"options":{l:r["options"][k] for l,k in new.items()}})
            key[uid]={"original":r["id"],"seat":seat,"map":new}
        dump(out/f"packet-{seat}.json",sorted(packet,key=lambda r:r["id"]))
    dump(out/"map.json",key)

def score(a):
    key=json.loads(a.map.read_text())
    a.temp.mkdir(exist_ok=True,parents=True)
    for seat in range(4):
        out=[]
        for line in (a.first/f"first-{seat}.txt").read_text().splitlines():
            parts=line.split()
            if len(parts)!=3 or parts[0] not in key:
                continue
            uid,f,w=parts
            k=key[uid]
            assert k["seat"]==seat
            out.append(" ".join((k["original"],k["map"].get(f,"!"),k["map"].get(w,"?" if w=="?" else "!"))))
        (a.temp/f"first-{seat}.txt").write_text("\n".join(out)+"\n")
    root=Path(__file__).resolve().parent
    subprocess.run([sys.executable,str(root/"score.py"),str(root/"cases.json"),str(root/"support-input.txt"),str(a.temp),str(a.temp/"scores")],check=True)
    def obs(p):
        with p.open() as f:
            return {r["id"]:r for r in csv.DictReader(f)}
    primary=obs(root/"scores/observations.csv")
    repeat=obs(a.temp/"scores/observations.csv")
    agg=json.loads((a.temp/"scores/summary.json").read_text())
    result={k:agg[k] for k in ["native","R","W"]}
    result["agreement"]={}
    result["committed_wrong_ids"]={}
    for condition in ["R","W"]:
        rows=[r for r in repeat.values() if r["condition"]==condition]
        result["agreement"][condition]={field:sum(r[field]==primary[r["id"]][field] for r in rows) for field in ["forced","warranted"]}
        result["committed_wrong_ids"][condition]=[r["source_id"] for r in rows if r["warranted"] not in (r["gold"],"?")]
    dump(a.out,result)

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    b=sub.add_parser('build')
    b.add_argument('source',type=Path)
    b.add_argument('out',type=Path)
    s=sub.add_parser('score')
    for n in ('map','first','temp','out'):
        s.add_argument(n,type=Path)
    a=p.parse_args()
    if a.action=='build':
        build(a.source,a.out)
    else:
        score(a)

if __name__=="__main__":
    main()
