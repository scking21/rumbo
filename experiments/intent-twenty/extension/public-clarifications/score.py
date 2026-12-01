#!/usr/bin/env python3
"""Score frozen first responses. Writes no upstream text or free-form responses."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import string

def read_codes(path, width):
    rows={}
    for line in path.read_text().splitlines():
        parts=line.split()
        if len(parts)==width and parts[0] not in rows:
            rows[parts[0]]=parts[1:]
        elif parts:
            rows[parts[0]]=["!"]*(width-1)
    return rows

def dump(path, value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n")

def table(path, rows):
    with path.open("w", newline="") as f:
        w=csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

def summarize_topic(rows, name):
    groups={}
    for row in rows:
        g=groups.setdefault(row["topic_id"],{"topic_id":row["topic_id"],"stratum":row["stratum"],"R":0,"W":0,"R_rows":0,"W_rows":0})
        cond=row["condition"]
        g[cond]+=row[name+"_hit"]
        g[cond+"_rows"]+=1
    for g in groups.values():
        assert g["R_rows"]==g["W_rows"]==2
        g["delta"]=(g["R"]-g["W"])/2
    return [groups[k] for k in sorted(groups)]

def paired(rows, outcome):
    per_target={}
    for row in rows:
        per_target.setdefault(row["source_id"],{})[row["condition"]]=row[outcome+"_hit"]
    pairs=Counter((z["W"],z["R"]) for z in per_target.values())
    topics=summarize_topic(rows,outcome)
    return {"targets":len(per_target),"topics":len(topics),"retained_hits":sum(r["R"] for r in topics),"withheld_hits":sum(r["W"] for r in topics),
            "gain_targets":pairs[0,1],"loss_targets":pairs[1,0],"both_correct_targets":pairs[1,1],"both_wrong_targets":pairs[0,0],
            "improved_topics":sum(t["delta"]>0 for t in topics),"worse_topics":sum(t["delta"]<0 for t in topics),"tied_topics":sum(t["delta"]==0 for t in topics),
            "mean_paired_topic_gain":round(sum(t["delta"] for t in topics)/len(topics),6)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("cases",type=Path)
    p.add_argument("support",type=Path)
    p.add_argument("first_directory",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    cases=json.loads(a.cases.read_text())
    support=read_codes(a.support,2)
    readers={i:read_codes(a.first_directory/f"first-{i}.txt",3) for i in range(4)}
    rows=[]
    norm=[]
    for case in cases:
        for t in case["targets"]:
            collision=int(len(t["same_answer_ids"])>1)
            for o in t["observations"]:
                forced,warranted=readers[o["seat"]].get(o["id"],["!","!"])
                letters=string.ascii_uppercase[:len(case["option_facet_ids"])]
                if forced not in list(letters):
                    forced="!"
                if warranted not in list(letters)+["?"]:
                    warranted="!"
                retained=o["condition"]=="R"
                expected=support[t["analyst_id"]][0] if retained and not collision else "?"
                mechanical=int(not retained or collision)
                rows.append({"topic_id":case["topic_id"],"question_id":case["question_id"],"source_id":t["source_id"],"stratum":case["stratum"],
                    "id":o["id"],"seat":o["seat"],"condition":o["condition"],"gold":t["gold"],"forced":forced,"warranted":warranted,
                    "lexical":o["lexical"],"forced_hit":int(forced==t["gold"]),"lexical_hit":int(o["lexical"]==t["gold"]),
                    "warranted_hit":int(warranted==t["gold"]),"abstained":int(warranted=="?"),"collision":collision,
                    "mechanically_indeterminate":mechanical,"analyst_retained":support[t["analyst_id"]][0],"warrant_expected":expected,
                    "evidence_aligned":int(warranted==expected)})
                norm.append({"id":o["id"],"reader":o["seat"],"forced":forced,"warranted":warranted})
    table(a.out/"normalized-first.csv",sorted(norm,key=lambda r:(r["reader"],r["id"])))
    table(a.out/"observations.csv",rows)
    full={"native":paired(rows,"forced"),"lexical":paired(rows,"lexical")}
    topic_rows=summarize_topic(rows,"forced")
    lexical_by_topic={r["topic_id"]:r for r in summarize_topic(rows,"lexical")}
    for r in topic_rows:
        lex=lexical_by_topic[r["topic_id"]]
        r["lex_R"]=lex["R"]
        r["lex_W"]=lex["W"]
        r["lex_delta"]=lex["delta"]
    table(a.out/"topics.csv",topic_rows)
    for group in ("collision","unrestricted"):
        group_rows=[r for r in rows if r["stratum"]==group]
        full[group]={"native":paired(group_rows,"forced"),"lexical":paired(group_rows,"lexical")}
    for cond in ("R","W"):
        q=[r for r in rows if r["condition"]==cond]
        M=[r for r in q if r["mechanically_indeterminate"]]
        U=[r for r in q if r["warrant_expected"]=="?"]
        full[cond]={"n":len(q),"warranted_gold":sum(r["warranted_hit"] for r in q),"abstains":sum(r["abstained"] for r in q),
                    "wrong_commitments":sum(r["warranted"] not in (r["gold"],"?") for r in q),
                    "mechanically_indeterminate":len(M),"mechanical_abstains":sum(r["abstained"] for r in M),
                    "all_expected_abstain":len(U),"expected_abstain_matched":sum(r["abstained"] for r in U),
                    "expected_unique":len(q)-len(U),"unique_matched":sum(r["evidence_aligned"] for r in q if r["warrant_expected"]!="?"),
                    "analyst_unique_disagrees_gold":sum(r["warrant_expected"] not in (r["gold"],"?") for r in q),
                    "evidence_aligned":sum(r["evidence_aligned"] for r in q),"invalid_forced":sum(r["forced"]=="!" for r in q),
                    "invalid_warranted":sum(r["warranted"]=="!" for r in q)}
    dump(a.out/"summary.json",full)

if __name__=="__main__":
    main()
