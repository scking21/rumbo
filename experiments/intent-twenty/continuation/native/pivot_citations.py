"""Secondary citation audit on paired cases with a single changed same-role turn."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument("artifact",type=Path)
args=p.parse_args()
base=args.artifact
families=defaultdict(list)
for origin in ("a","b"):
    for line in (base/f"inputs/{origin}/public.jsonl").read_text().splitlines():
        row=json.loads(line)
        families[origin,str(row["group"])].append(row)
decisions=defaultdict(list)
for line in (base/"scored/decisions.jsonl").read_text().splitlines():
    r=json.loads(line)
    decisions[r["origin"],r["source"]].append(r)
records=[]
group_counts=defaultdict(int)
for (origin,group),members in sorted(families.items()):
    left,right=members
    a,b=left["transcript"],right["transcript"]
    if len(a)!=len(b) or [x["role"] for x in a]!=[x["role"] for x in b]:
        continue
    if sorted(left["actions"])!=sorted(right["actions"]):
        continue
    changes=[n for n,(x,y) in enumerate(zip(a,b),1) if x["text"]!=y["text"]]
    if len(changes)!=1:
        continue
    pivot=changes[0]
    gold_actions=[]
    for source in members:
        rows=decisions[origin,str(source["id"])]
        gold=rows[0]["gold"]
        gold_actions.append(("question",None) if gold=="ASK" else ("action",source["actions"][{"A":0,"B":1}[gold]]))
    flips=gold_actions[0]!=gold_actions[1]
    group_counts["qualifying_families"]+=1
    group_counts["decision_changing_families"]+=int(flips)
    for source in members:
        for r in decisions[origin,str(source["id"])]:
            cites=set(r["turns"] or [])
            records.append([origin,group,r["id"],r["policy"],flips,pivot,pivot in cites,len(cites),len(a),set(range(1,len(a)+1)).issubset(cites),r["endpoint"]])
header=["origin","group","case","policy","gold_changes_across_pair","sole_changed_turn","cited_sole_change","distinct_citations","conversation_turns","cited_all_turns","endpoint"]
with (base/"scored/pivot-citations.tsv").open("w",newline="") as stream:
    writer=csv.writer(stream,dialect=csv.excel_tab,lineterminator="\n")
    writer.writerow(header)
    writer.writerows(records)
counts=dict(group_counts)
for arm in ("ordinary","evidence"):
    filtered=[r for r in records if r[3]==arm and r[4]]
    counts[arm]={"eligible_decisions":len(filtered),"cited_changed_turn":sum(r[6] for r in filtered),
                 "cited_all_turns":sum(r[9] for r in filtered),"correct_without_citing_change":sum(not r[6] and r[10]=="correct" for r in filtered)}
(base/"scored/pivot-summary.json").write_text(json.dumps(counts,indent=2)+"\n")
print(json.dumps(counts))
