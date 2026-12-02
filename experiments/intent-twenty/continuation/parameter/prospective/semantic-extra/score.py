"""Score the blinded full-information pass and the review-only routing comparison."""
import argparse
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
TRIAL=HERE.parent
sys.path.insert(0,str(TRIAL.parent))
import semantic_score
import replay


def run():
    blind=semantic_score.score(TRIAL/"holdout2",HERE/"predictions.json")
    keyed={j["id"]:j for j in blind["judgments"]}
    blind["strict_joint"]=sum(r["score"]["joint"] and bool(r["direct_attested"]) for r in keyed.values())
    grade=[r for r in replay.read(TRIAL/"evidence/judgments.json") if r["suite"]=="new_transfer"]
    arms={}
    for arm in ("v2","broad","parameter","veto"):
        rows=[r for r in grade if r["arm"]==arm]
        routed=[r["id"] for r in rows if r["actual"]=="review"]
        merged=[keyed[r["id"]] if r["id"] in routed else r for r in rows]
        arms[arm]={"selected_full_readings":len(routed),"routed_ids":routed,"joint":sum(r["score"]["joint"] for r in merged),
                   "strict_joint":sum(r["score"]["joint"] and bool(r["direct_attested"]) for r in merged),
                   "unsupported_reports":[r["id"] for r in merged if r["actual"]=="report" and r["gold"]!="report"],
                   "unnecessary_reviews":[r["id"] for r in merged if r["actual"]=="review" and r["gold"]=="report"]}
    return {"semantic":blind,"review_only_routing":arms}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    a.out.write_text(json.dumps(run(),indent=2)+"\n")
