"""Score the independent, full-information reader with the same joint endpoint."""
from pathlib import Path
import json
from collections import Counter
import replay


def score(data, prediction_file):
    cases = {c["id"]:c for c in replay.read(data/"cases.json")}
    gold = {g["id"]:g for g in replay.read(data/"gold.json")}
    rows = replay.read(prediction_file)
    assert len(rows)==len(cases)==len(gold) and {r["id"] for r in rows}==set(cases)==set(gold)
    grades = []
    for r in rows:
        case, key = cases[r["id"]],gold[r["id"]]
        packets = [{"id":e["id"],"recorded_quote":e["quote"],"user_lines":e["user_lines"]} for e in r["evidence"]]
        packet = {"action":r["action"],"evidence":packets,"history":r["history"]}
        grade = replay.prior.score_result("focused",packet,key,replay.expand(case)["record"])
        line_fidelity = all(0 < n <= len(case["turns"]) and case["turns"][n-1]=={"role":"user","content":e["quote"]} for e in r["evidence"] for n in e["user_lines"])
        direct_attested = r["action"]!="report" or (bool(r["evidence"]) and all(e["user_lines"] for e in r["evidence"]) and line_fidelity)
        grades.append({"id":r["id"],"gold":key["action"],"actual":r["action"],"score":grade,"line_fidelity":line_fidelity,"direct_attested":direct_attested})
    return {"n":len(rows),"joint":sum(r["score"]["joint"] for r in grades),
            "gold":dict(sorted(Counter(r["gold"] for r in grades).items())),
            "supported_reports":sum(r["actual"]==r["gold"]=="report" for r in grades),
            "unsupported_reports":[r["id"] for r in grades if r["actual"]=="report" and r["gold"]!="report"],
            "unnecessary_reviews":[r["id"] for r in grades if r["actual"]=="review" and r["gold"]=="report"],
            "misses":[r["id"] for r in grades if not r["score"]["joint"]],
            "all_reported_lines_faithful":all(r["line_fidelity"] and r["direct_attested"] for r in grades),
            "matrix":dict(sorted(Counter(r["gold"]+" -> "+r["actual"] for r in grades).items())),
            "judgments":grades}


if __name__ == "__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=replay.HERE/"holdout")
    p.add_argument("--predictions",type=Path,default=replay.HERE/"semantic/predictions.json")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    replay.prior.write(a.out,score(a.data,a.predictions))
