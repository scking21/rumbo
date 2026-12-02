#!/usr/bin/env python3
"""Rebuild the study packets and scores from preserved responses, using Python's standard library."""
import argparse
import csv
import hashlib
import io
import json
import random
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent

def read(name):
    return json.loads((BASE / name).read_text())

def save(name, data):
    (BASE / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

def verify_frozen():
    for line in (BASE / "frozen/SHA256SUMS").read_text().splitlines():
        checksum, name = line.split()
        if hashlib.sha256((BASE / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Changed frozen asset: {name}")

def decoder_packets():
    design, key = read("frozen/design.json"), read("frozen/key.json")
    enc = {e:read(f"raw/{e}.json") for e in ("E1","E2")}
    for label, order in [("D1","37281546"),("D2","64518273")]:
        packet=[]
        for i in order:
            cid=f"C{i}"
            encoder=design["assignments"][cid][label]
            packet.append({"id":cid, "request":design["decoder_prompt"], "handoff":enc[encoder][cid],"questions":[q["question"] for q in key[cid] if q["queried"]]})
        save(f"packets/{label}.json",packet)

def score_packets():
    key=read("frozen/key.json")
    design=read("frozen/design.json")
    records=[]
    for decoder in ("D1","D2"):
        packet=read(f"packets/{decoder}.json")
        answers=read(f"raw/{decoder}.json")
        assert set(answers)==set(key)
        for case in packet:
            cid=case["id"]
            encoder=design["assignments"][cid][decoder]
            selected=[q for q in key[cid] if q["queried"]]
            assert len(answers[cid])==len(selected)==4
            for i,(q,answer) in enumerate(zip(selected,answers[cid])):
                records.append(({"case":cid,"field":q["field"],"encoder":encoder,"decoder":decoder,"budget":design["assignments"][cid][encoder]},
                     {"question":q["question"],"resolved":q["gold"] is not None,"gold":q["gold"],"handoff":case["handoff"],"answer":answer}))
    random.Random(20261201).shuffle(records)
    codebook={}
    packet=[]
    for i,(code,record) in enumerate(records,1):
        token=f"R{i:03}"
        codebook[token]=code
        packet.append({"token":token,**record})
    save("packets/adjudicate.json",packet)
    save("results/scorer_crosswalk.json",codebook)

def make_results():
    masked={r["token"]:r for r in read("packets/adjudicate.json")}
    cross=read("results/scorer_crosswalk.json")
    judgments=read("raw/judgments.json")
    assert set(masked)==set(cross)==set(judgments)
    rows=[]
    for token in masked:
        r,c,j=masked[token],cross[token],judgments[token]
        assert j["class"] in {"correct_commitment","incorrect_commitment","abstention"}
        assert j["grounded"] in {True,False,None}
        assert (j["class"]=="abstention")==(j["grounded"] is None)
        assert not (j["class"]=="correct_commitment" and not r["resolved"])
        correct=j["class"]=="correct_commitment" or (not r["resolved"] and j["class"]=="abstention")
        rows.append({**c,"token":token,"question":r["question"],"resolved":r["resolved"],"gold":r["gold"],"answer":r["answer"],"class":j["class"],"grounded":j["grounded"],"correct":correct})
    rows.sort(key=lambda x:(x["case"],x["budget"],x["field"]))
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    (BASE/"results/items.csv").write_text(buf.getvalue())
    margins={}
    for budget in (35,85):
        arm=[r for r in rows if r["budget"]==budget]
        margins[str(budget)]={"n":len(arm),"correct":sum(r["correct"] for r in arm),
            "resolved_correct":sum(r["correct"] and r["resolved"] for r in arm),
            "resolved_total":sum(r["resolved"] for r in arm),
            "unresolved_correct":sum(r["correct"] and not r["resolved"] for r in arm),
            "unresolved_total":sum(not r["resolved"] for r in arm),
            "all_abstentions":sum(r["class"]=="abstention" for r in arm),
            "resolved_abstentions":sum(r["class"]=="abstention" and r["resolved"] for r in arm),
            "wrong_commitments":sum(r["class"]=="incorrect_commitment" for r in arm),
            "handoff_unsupported_commitments":sum(r["grounded"] is False for r in arm),
            "wrong_or_handoff_unsupported_commitments":sum(r["class"]=="incorrect_commitment" or r["grounded"] is False for r in arm)}
    bycase={}
    for cid in sorted({r["case"] for r in rows}):
        data={budget:{r["field"]:r["correct"] for r in rows if r["case"]==cid and r["budget"]==budget} for budget in (35,85)}
        a,b=data[35],data[85]
        assert set(a)==set(b) and len(a)==4
        bycase[cid]={"35_correct":sum(a.values()),"85_correct":sum(b.values()),
            "85_gains":sum(b[k] and not a[k] for k in a),"85_losses":sum(a[k] and not b[k] for k in a),
            "both_correct":sum(a[k] and b[k] for k in a), "both_incorrect":sum(not a[k] and not b[k] for k in a)}
    design=read("frozen/design.json")
    words={}
    for e in ("E1","E2"):
        for cid,summary in read(f"raw/{e}.json").items():
            budget=design["assignments"][cid][e]
            count=len(summary.split())
            words[f"{cid}-{budget}"]={"encoder":e,"count":count,"overbudget":count>budget}
    save("results/totals.json",{"arms":margins,"by_case":bycase,"word_counts":words})
    return margins

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=["decode","adjudicate","results","all"])
    stage=p.parse_args().stage
    verify_frozen()
    if stage in ("decode","all"):
        decoder_packets()
    if stage in ("adjudicate","all"):
        score_packets()
    if stage in ("results","all"):
        print(json.dumps(make_results(),indent=2))
