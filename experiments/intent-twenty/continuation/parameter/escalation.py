"""Descriptive routing and subgroup audit on the two already-frozen prediction streams."""
from collections import Counter
from pathlib import Path
import argparse
import re
import replay
import semantic_score


def analyze(data, results, semantic_path):
    inputs = replay.load_inputs(data)
    cases, gold = inputs["hidden"]
    groups = {}
    for line in (data/"README.md").read_text().splitlines():
        if line.startswith("|") and "p-" in line:
            label, domain, ids = [field.strip() for field in line.strip("|").split("|")]
            for key in re.findall(r"p-[a-z0-9]+",ids):
                assert key not in groups
                groups[key] = label
    assert set(groups)=={c["id"] for c in cases}
    human = {row["id"]:row for row in semantic_score.score(data,semantic_path)["judgments"]}
    grades = replay.read(results/"judgments.json")
    candidate = {(r["id"],r["arm"]):r for r in grades if r["suite"]=="hidden"}
    controlled = {}
    for c,g in zip(sorted(cases,key=lambda x:x["id"]),sorted(gold,key=lambda x:x["id"])):
        assert c["id"]==g["id"]
        for key in g["evidence"]:
            item = next(i for i in c["record"]["items"] if i["id"]==key)
            user = [t["content"] for t in c["messages"] if t["role"]=="user"]
            assert any(item["quote"] in turn for turn in user)
        controlled[c["id"]] = {
            "expected_quote_is_entire_turn":all(any(t["role"]=="user" and t["content"]==item["quote"] for t in c["messages"])
                for item in c["record"]["items"] if item["id"] in g["evidence"]),
            "product_retrieval_matches":candidate[c["id"],"v2"]["score"]["evidence"],
            "gold_action":g["action"]}
    output={"groups":len(set(groups.values())),"group_by_id":groups,"profile":controlled,"arms":{}}
    for a in replay.ARM_NAMES:
        ids = sorted(groups)
        had, routed, merged = {},[],{}
        for key in ids:
            initial = candidate[key,a]
            did_route = initial["actual"]=="review"
            if did_route:
                routed.append(key)
            final = human[key] if did_route else initial
            had[key] = initial["joint"]
            merged[key] = {"routed":did_route,"joint":final["score"]["joint"],
                           "strict_joint":bool(final["score"]["joint"] and final["direct_attested"]),
                           "gold":final["gold"],"actual":final["actual"]}
        wrong = {k for k in ids if candidate[k,a]["actual"]=="report" and candidate[k,a]["gold"]!="report"}
        lost = {k for k in ids if candidate[k,"v2"]["joint"] and not had[k]}
        gained = {k for k in ids if not candidate[k,"v2"]["joint"] and had[k]}
        present = lambda selection: sorted({groups[k] for k in selection})
        retrieved = [k for k in ids if controlled[k]["product_retrieval_matches"]]
        output["arms"][a]={
            "standalone_complete_groups":len(set(groups.values())-set(present([k for k in ids if not had[k]]))),
            "groups_with_unsupported_reports":present(wrong),
            "groups_with_at_least_one_gain_over_v2":present(gained),"groups_with_at_least_one_loss_to_v2":present(lost),
            "exact_retrieval_subgroup":{"n":len(retrieved),"joint":sum(had[k] for k in retrieved)},
            "routed_count":len(routed), "routed_ids":routed,
            "escalated_joint":sum(x["joint"] for x in merged.values()),
            "escalated_strict_joint":sum(x["strict_joint"] for x in merged.values()),
            "escalated_misses":[k for k,x in merged.items() if not x["joint"]],
            "escalated_unsupported_reports":[k for k,x in merged.items() if x["actual"]=="report" and x["gold"]!="report"],
            "group_complete_after_escalation":len(set(groups.values())-set(present([k for k in ids if not merged[k]["joint"]]))),
            "per_case":merged}
    output["semantic"]={"calls_if_every_case_read":len(human),"joint":sum(x["score"]["joint"] for x in human.values()),
                        "joint_with_full_turn_direct":sum(x["score"]["joint"] and bool(x["direct_attested"]) for x in human.values()),
                        "direct_reports_with_full_turn":sum(x["actual"]=="report" and bool(x["direct_attested"]) for x in human.values()),
                        "substring_only_direct_reports":[k for k,x in human.items() if x["actual"]=="report" and not x["direct_attested"]]}
    return output


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=replay.HERE/"holdout")
    p.add_argument("--predictions",type=Path,default=replay.HERE/"semantic/predictions.json")
    p.add_argument("--results",type=Path,default=replay.HERE/"evidence")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    replay.prior.write(a.out,analyze(a.data,a.results,a.predictions))
