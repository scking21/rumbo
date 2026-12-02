"""Export reader decisions and family counts to human-readable TSV."""
import csv
import json
from pathlib import Path

base=Path(__file__).resolve().parent
scored=base/"scored"
rows=[json.loads(line) for line in (scored/"decisions.jsonl").read_text().splitlines()]
summary=json.loads((scored/"summary.json").read_text())
by_desk={p.stem:{c["id"]:c for c in json.loads(p.read_text())["cases"]} for p in (base/"collection"/"packets").glob("*.json")}
arms=("ordinary","evidence")

def tsv(name, header, records):
    with (scored/name).open("w",newline="",encoding="utf-8") as stream:
        writer=csv.writer(stream,dialect=csv.excel_tab,lineterminator="\n")
        writer.writerow(header)
        writer.writerows(records)

def annotation(r):
    case=by_desk[r["desk"]][r["id"]]
    turns=r["turns"] or []
    turn_by_n={t["turn"]: t for t in case["conversation"]}
    quoted=" / ".join(f"{t} {turn_by_n[t]['role']}: {turn_by_n[t]['text']}" for t in turns if t in turn_by_n)
    choice=r["printed_choice"]
    action=case.get(choice,"") if choice in ("A","B") else ""
    return [r["id"],r["origin"],r["group"],r["source"],r["policy"],r["desk"],r["gold"],r["canonical_choice"],r["endpoint"],action,",".join(map(str,turns)),quoted,r["question"],r["author_reason"]]

tsv("choice-evidence.tsv",["case","origin","matched_group","author_case","prompt","desk","gold","chosen_canonical","endpoint","chosen_action","cited_turns","cited_conversation","ask_wording","author_reason"],
    (annotation(r) for r in sorted(rows,key=lambda r:(r["origin"],r["group"],r["source"],r["policy"]))))
tsv("family-counts.tsv",["origin","matched_group","cases_per_policy","ordinary_correct","evidence_correct","ordinary_unsupported","evidence_unsupported","ordinary_unnecessary_ask","evidence_unnecessary_ask"],
    ([key.split("/",1)[0],key.split("/",1)[1],v["ordinary"]["n"]]+[v[arm][metric] for metric in ("correct","unsupported_action","unnecessary_ask") for arm in arms] for key,v in summary["family"].items()))

diff=[]
for identifier in sorted({r["id"] for r in rows}):
    o,e=[next(r for r in rows if r["id"]==identifier and r["policy"]==arm) for arm in arms]
    turns_o=o["turns"] or []
    turns_e=e["turns"] or []
    a,b=set(turns_o),set(turns_e)
    diff.append([identifier,o["origin"],o["group"],o["source"],o["endpoint"],e["endpoint"],",".join(map(str,turns_o)),",".join(map(str,turns_e)),a==b,
                 len(a&b)/len(a|b) if a|b else "",o["question"],e["question"]])
tsv("paired-evidence.tsv",["case","origin","matched_group","author_case","ordinary_endpoint","evidence_endpoint","ordinary_turns","evidence_turns","same_cited_turn_set","jaccard","ordinary_question","evidence_question"],diff)
