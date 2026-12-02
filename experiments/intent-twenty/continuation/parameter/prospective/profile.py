"""Compact post-run tables for the retained joint scores and all pairwise transitions."""
from collections import Counter
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def main():
    summary=json.loads((HERE/"evidence/summary.json").read_bytes())
    grades=json.loads((HERE/"evidence/judgments.json").read_bytes())
    citations={}
    for s,arms in summary["suites"].items():
        citations[s]={}
        for a,k in arms.items():
            rows=[r for r in grades if r["suite"]==s and r["arm"]==a]
            citations[s][a]={"n":k["n"],"gold":k["gold"],"action":k["action"],"joint":k["joint"],"current_ids":k["exact_evidence"],
                              "supported_reports":k["supported_reports"],"unsupported_reports":len(k["unsupported_reports"]),
                              "unnecessary_reviews":len(k["unnecessary_reviews"]),"wrong_no_matches":sum(r["actual"]=="no_match" and r["gold"]!="no_match" for r in rows),
                              "all_returned_lines_correct":all(r["line_fidelity"] and r["direct_attested"] for r in rows)}
        print(s,citations[s])
    cases=json.loads((HERE/"holdout2/cases.json").read_bytes())
    data_gold=json.loads((HERE/"holdout2/gold.json").read_bytes())
    assert all(any(t["role"]=="user" and t["content"]==i["quote"] for t in c["turns"]) for c in cases for i in c["items"])
    return {"counts":citations,"new_cases":len(cases),"new_records":sum(len(c["items"]) for c in cases),
            "new_all_item_quotes_whole_user_turns":True,"new_families":dict(Counter(r["family"] for r in data_gold)),
            "paired":summary["pairs"]}


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.write_text(json.dumps(main(),indent=2)+"\n")
