#!/usr/bin/env python3
"""Construct private query packets and public text-free keys from pinned Qulac."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import string

COMMIT = "89d156280b75b2107bec9d719bfcbab76e54ce96"
DATA_SHA = "da3c775efcb88e0cb48a530445812ee2a896d36b443459c7847cfdcef8024838"
SALT = "Qulac/Rumbo/public-facets/v1/"
FRAME = [3, 7, 8, 9, 11, 13, 14, 18, 21, 27, 28, 29, 31, 33, 35, 37, 38, 39, 41, 42, 43, 44, 49, 53, 58, 59, 65, 69, 73, 76, 80, 86, 87, 91, 96, 101, 102, 110, 118, 119, 125, 127, 132, 137, 144, 145, 146, 153, 154, 155, 157, 160, 161, 164, 165, 167, 170, 171, 174, 176, 178, 180, 181, 183, 187, 190, 191, 192, 193, 194, 197, 198, 200]
STOP = set("a an and are as at be by can do does for from how i in is it me my of on or that the there they this to what where which with would you your".split())
ROLES = ["0R", "0W", "1R", "1W"]

def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n")

def h(*parts):
    return sha256((SALT + "|".join(map(str,parts))).encode()).hexdigest()

def norm(text):
    return " ".join(text.casefold().split())

def tok(s):
    return Counter(t for t in re.findall(r"[a-z0-9]+",s.casefold()) if t not in STOP)

def lexical(options, query, question, answer):
    facets = [tok(x) for x in options]
    df = Counter(t for v in facets for t in v)
    def weight(t):
        return math.log((1+len(facets))/(1+df[t]))+1
    terms = tok(query)+tok(question)+tok(answer)+tok(answer)
    def cosine(v):
        x = sum(n*terms[t]*weight(t)**2 for t,n in v.items())
        size = math.sqrt(sum((n*weight(t))**2 for t,n in v.items())*sum((n*weight(t))**2 for t,n in terms.items()))
        return x / size if size else 0.0
    scores = [cosine(v) for v in facets]
    return string.ascii_uppercase[max(range(len(scores)), key=scores.__getitem__)]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("dataset",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    raw=a.dataset.read_bytes()
    assert sha256(raw).hexdigest()==DATA_SHA
    x=json.loads(raw)
    bytopic=defaultdict(set)
    groups=defaultdict(list)
    for i,uid in x["topic_facet_question_id"].items():
        t,f,q=uid.split("-")
        t,f=int(t),int(f)
        if t not in FRAME:
            continue
        bytopic[t].add(f)
        if not q.isdigit():
            continue
        groups[t,int(q)].append({k:x[k][i] for k in ("topic","question","facet_desc","answer")} | {"uid":uid,"f":f})
    valid=defaultdict(list)
    collision=defaultdict(list)
    for (t,q), rows in groups.items():
        nf=len(bytopic[t])
        if nf<3 or len(rows)!=nf or {r["f"] for r in rows}!=bytopic[t]:
            continue
        if len({(r["topic"],r["question"]) for r in rows})!=1:
            continue
        if any(any(not isinstance(r[k],str) or not r[k].strip() for k in ("topic","question","facet_desc","answer")) for r in rows):
            continue
        if len({norm(r["facet_desc"]) for r in rows})!=nf:
            continue
        ans=Counter(norm(r["answer"]) for r in rows)
        if len(ans)<2:
            continue
        valid[t].append(q)
        if max(ans.values())>1:
            collision[t].append(q)
    controls=sorted(collision,key=lambda t:h("collision-topic",t))[:4]
    ordinary=sorted(set(valid)-set(controls),key=lambda t:h("ordinary-topic",t))[:12]
    assert len(controls)==4 and len(ordinary)==12
    topics=sorted(controls+ordinary,key=lambda t:h("schedule",t))
    a.out.mkdir(exist_ok=True,parents=True)
    readers={s:[] for s in range(4)}
    analyst=[]
    cases=[]
    for j,t in enumerate(topics):
        col=t in controls
        q=min(collision[t] if col else valid[t],key=lambda q:h("question",t,q))
        rows=groups[t,q]
        ordered=sorted(rows,key=lambda r:h("option",t,q,r["f"]))
        opts={string.ascii_uppercase[i]:r["facet_desc"] for i,r in enumerate(ordered)}
        keys={r["f"]:string.ascii_uppercase[i] for i,r in enumerate(ordered)}
        same=lambda r:[v for v in rows if norm(v["answer"])==norm(r["answer"])]
        seq=sorted(rows,key=lambda r:h("target",r["uid"]))
        r0=next(r for r in seq if not col or len(same(r))>1)
        r1=next(r for r in seq if norm(r["answer"])!=norm(r0["answer"]))
        records=[]
        for z,r in enumerate([r0,r1]):
            base={"query":r["topic"],"question":r["question"],"options":opts}
            aid=h("analyst",r["uid"])[:12]
            analyst.append(base | {"id":aid,"reply":r["answer"]})
            obs=[]
            for cond in "RW":
                role=ROLES.index(f"{z}{cond}")
                seat=(role-j)%4
                rid=h("task",r["uid"],cond)[:12]
                readers[seat].append(base | {"id":rid} | ({"reply":r["answer"]} if cond=="R" else {}))
                obs.append({"id":rid,"seat":seat,"condition":cond,"lexical":lexical(list(opts.values()),r["topic"],r["question"],r["answer"] if cond=="R" else "")})
            records.append({"source_id":r["uid"],"gold":keys[r["f"]],"analyst_id":aid,"same_answer_ids":sorted(v["uid"] for v in same(r)),"observations":obs})
        cases.append({"topic_id":t,"question_id":q,"stratum":"collision" if col else "unrestricted","option_facet_ids":[r["f"] for r in ordered],"targets":records})
    dump(a.out/"cases.json",cases)
    dump(a.out/"frame-counts.json",{"frame":len(FRAME),"eligible":len(valid),"collision_eligible":len(collision),"eligible_ids":sorted(valid),"collision_eligible_ids":sorted(collision)})
    dump(a.out/"analyst.json", sorted(analyst,key=lambda r:r["id"]))
    for s,items in readers.items():
        assert len(items)==len(topics)
        dump(a.out/f"packet-{s}.json",sorted(items,key=lambda r:r["id"]))

if __name__=="__main__":
    main()
