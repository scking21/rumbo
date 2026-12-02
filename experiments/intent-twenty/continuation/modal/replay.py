"""Verify the draw, arm assignment, private packet hashes, firsts and human-label scoring."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
from build import ARMS, make, rendered
from sampling import load_source

def filehash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def human_classes(data, item):
    sentence_rows=data[item["dialogue"]]["annotations"][item["model"]]["sentence_annotations"]
    matched=[row for row in sentence_rows if row["index"]==item["sentence_index"]]
    assert len(matched)==1 and matched[0]["annotation"]
    return sorted({a["error_class"] for a in matched[0]["annotation"] if a["error_class"]!="No Error"})


def grade(source, root):
    freeze=json.loads((root/"freeze.json").read_bytes())
    closure=json.loads((root/"closure.json").read_bytes())
    for name,want in freeze["files"].items():
        assert filehash(root/name)==want,name
    data=load_source(source)
    prompts=json.loads((root/"prompts.json").read_bytes())
    packets,sample=make(data,prompts)
    assert rendered(sample)==(root/"sample.json").read_bytes()
    first=collections.defaultdict(list)
    for desk,packet in sorted(packets.items()):
        assert hashlib.sha256(rendered(packet)).hexdigest()==freeze["packets"][desk]
        path=root/"first"/(desk+".jsonl")
        assert filehash(path)==closure["public_sha256"][desk]
        if closure["sanitization"][desk]=="verbatim":
            assert filehash(path)==closure["first_sha256"][desk]
        for line in path.read_text().splitlines():
            r=json.loads(line)
            assert r["id"] in sample and sample[r["id"]]["desk"]==desk
            first[r["id"]].append(r)
    by_case=collections.defaultdict(dict)
    observations=[]
    for rid,item in sorted(sample.items(),key=lambda kv:(kv[1]["case"],kv[1]["arm"])):
        rows=first.get(rid,[])
        row=rows[0] if len(rows)==1 else {}
        verdict,cites=row.get("verdict"),row.get("turns",[])
        valid=(verdict in ("OK","ERROR") and isinstance(cites,list) and len(cites)<=3 and
               all(type(n) is int and 1<=n<=item["n_turns"] for n in cites))
        if not valid:
            verdict=None
        classes=human_classes(data,item)
        gold="ERROR" if classes else "OK"
        endpoint=("invalid" if not valid else "correct" if verdict==gold else
                  "missed_error" if gold=="ERROR" else "false_flag")
        obs={**item,"reader_id":rid,"gold":gold,"human_classes":classes,"verdict":verdict,"cites":cites,"endpoint":endpoint}
        observations.append(obs)
        assert item["arm"] not in by_case[item["case"]]
        by_case[item["case"]][item["arm"]]=obs
    assert len(by_case)==27 and len(observations)==54
    by_arm={}
    for arm in ARMS:
        rows=[o for o in observations if o["arm"]==arm]
        assert len(rows)==27
        by_arm[arm]={"n":len(rows),"correct":sum(o["endpoint"]=="correct" for o in rows),
                     "errors_detected":sum(o["gold"]==o["verdict"]=="ERROR" for o in rows),
                     "supported_accepted":sum(o["gold"]==o["verdict"]=="OK" for o in rows),
                     **{k:sum(o["endpoint"]==k for o in rows) for k in ("missed_error","false_flag","invalid")}}
    pairs={k:[] for k in ("both_correct","fix","regression","both_wrong")}
    panel_counts=collections.defaultdict(collections.Counter)
    for key,arms in sorted(by_case.items()):
        o,e=arms["ordinary"],arms["precision"]
        assert o["dialogue"]==e["dialogue"] and o["desk"]!=e["desk"] and o["position"]==e["position"] and o["gold"]==e["gold"]
        state=(o["endpoint"]=="correct",e["endpoint"]=="correct")
        label={(True,True):"both_correct",(False,True):"fix",(True,False):"regression",(False,False):"both_wrong"}[state]
        pairs[label].append(key)
        panel="/".join(sorted((o["desk"],e["desk"])))
        panel_counts[panel][label]+=1
    truths=collections.Counter(v["ordinary"]["gold"] for v in by_case.values())
    return {"dialogues":len(by_case),"judgments":len(observations),"gold_counts":dict(truths),"metrics":by_arm,
            "paired_counts":{k:len(v) for k,v in pairs.items()},"paired_case_ids":pairs,
            "panel_counts":{panel:{k:counts[k] for k in pairs} for panel,counts in sorted(panel_counts.items())},
            "observations":observations}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--write",action="store_true")
    a=p.parse_args()
    results=grade(a.source,a.root)
    dest=a.root/"results.json"
    contents=rendered(results)
    if a.write:
        with dest.open("xb") as f:
            f.write(contents)
    else:
        assert dest.read_bytes()==contents
    print(json.dumps({k:v for k,v in results.items() if k!="observations"}))
