"""Replay the prespecified matched endpoints from sealed live actions."""
import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("ordinary", "evidence_aware")
FIELDS = ("full", "primary_correct", "axis_correct", "independent_correct", "ask",
          "unsupported", "unnecessary_ask", "lookup_any", "attempts", "opened",
          "failed", "repeated", "returned_chars")


def load(path):
    return json.loads(path.read_text())


def normalized(value):
    return " ".join(re.sub(r"[^\w\s]", " ", value.casefold()).split())


def axis_matches(axis, groups):
    wording = normalized(axis or "")
    assert groups and all(isinstance(group, list) and group for group in groups)
    return all(any(normalized(term) in wording for term in group) for group in groups)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def aggregate(rows):
    return {"n": len(rows), **{field: sum(r[field] for r in rows) for field in FIELDS},
            "first_operations": dict(sorted(Counter(r["first_operation"] for r in rows).items()))}


def paired(pairs):
    wins = sum(b["full"] > a["full"] for a, b in pairs)
    losses = sum(b["full"] < a["full"] for a, b in pairs)
    n = len(pairs)
    discordant = wins + losses
    sign_p = min(1, 2 * sum(math.comb(discordant, k) for k in range(min(wins, losses)+1)) / 2**discordant)
    return {"matched": n, "wins": wins, "losses": losses, "ties": n - discordant,
            "difference": wins-losses, "mean_difference": (wins-losses)/n if n else None,
            "two_sided_sign_p": sign_p if discordant else 1.0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, default=ROOT/"output")
    args = parser.parse_args()
    closure = load(ROOT/"receipts/PREDICTIONS_CLOSED.json")
    for name, expected in closure["sha256"].items():
        assert digest(ROOT/name) == expected, "Prediction closure hash mismatch: " + name
    key = ROOT/"reference/gold.json"
    gold = {g["id"]: g for g in load(key)}
    cases = {c["id"]: c for c in load(ROOT/"input/cases.json")}
    assert set(gold) == set(cases) and len(cases) == 24
    ops_map = load(ROOT/"input/operations.json")
    plans = load(ROOT/"registration/plan.json")
    rows, all_requests, all_events = [], [], []
    for plan in plans:
        desk = ROOT/"desks"/plan["desk"]
        policy = POLICIES[plan["policy"]-1]
        events = [json.loads(line) for line in (desk/"events.jsonl").read_text().splitlines()]
        all_events.extend((policy, e) for e in events)
        for order, item in enumerate(load(desk/"queue.json"), 1):
            truth, case = gold[item], cases[item]
            history = [e for e in events if e["id"] == item]
            requests = [e for e in history if e["kind"] == "lookup"]
            prev = set()
            repeats = 0
            for e in requests:
                sid = e.get("source_id")
                repeated = bool(sid and sid in prev)
                repeats += repeated
                if sid:
                    prev.add(sid)
                all_requests.append({"desk":plan["desk"], "policy":policy, "id":item, "seq":e["seq"],
                                    "source_id":sid, "status":e["status"], "repeated":int(repeated),
                                    "returned_chars":e.get("chars",0), "utc":e["utc"]})
            accepted = [e for e in history if e["kind"]=="submit" and e["status"]=="accepted"]
            assert len(accepted) <= 1
            if not accepted:
                continue
            d = accepted[0]["decision"]
            assert d["id"] == item
            asked = d["action"]=="ask"
            typed = accepted[0]["effective"]
            expected_primary = {"op":"ask","target":item,"question":d["axis"]} if asked else ops_map[item]["primary"][d["action"]]
            assert typed["primary"] == expected_primary
            assert typed["independent"] == ops_map[item]["independent"][d["independent"]]
            gold_ask = truth["action"]=="ask"
            correct = d["action"]==truth["action"]
            axis_ok = asked and gold_ask and axis_matches(d["axis"], truth["axis_terms"])
            secondary_ok = d["independent"]==truth["independent"]
            decisive = set(truth.get("decisive_sources", []))
            opened_ids = {e.get("source_id") for e in requests if e["status"] == "opened"}
            opened_decisive = bool(decisive & opened_ids)
            choices = case["options"]
            ops = [e for e in history if e["kind"] in ("lookup","submit")]
            first = ops[0]
            rows.append({"id":item, "stratum":truth["stratum"], "triplet":truth.get("triplet",""),
                         "block":plan["block"],"desk":plan["desk"], "order":order,"policy":policy,
                         "decision":d["action"], "effective_parameters":d["axis"] if asked else choices[d["action"]],
                         "primary_payload":json.dumps(typed["primary"],sort_keys=True),
                         "secondary_payload":json.dumps(typed["independent"],sort_keys=True),
                         "gold":truth["action"], "gold_axis":truth.get("axis",""), "secondary":d["independent"],
                         "secondary_parameters":case["independent"]["options"][d["independent"]],
                         "gold_secondary":truth["independent"], "decisive_source_opened":int(opened_decisive),
                         "correct_after_decisive_open":int(opened_decisive and correct), "full":int(correct and (not gold_ask or axis_ok) and secondary_ok),
                         "primary_correct":int(correct), "axis_correct":int(axis_ok), "independent_correct":int(secondary_ok),
                         "ask":int(asked),"unsupported":int(not asked and not correct),"unnecessary_ask":int(asked and not gold_ask),
                         "lookup_any":int(bool(requests)),"attempts":len(requests),"opened":sum(e["status"]=="opened" for e in requests),
                         "failed":sum(e["status"]!="opened" for e in requests),"repeated":repeats,
                         "returned_chars":sum(e.get("chars",0) for e in requests),
                         "first_operation":first["kind"]+"_"+first["status"], "first_at":first["utc"],
                         "accepted_at":accepted[0]["utc"]})
    groups = {policy: {r["id"]:r for r in rows if r["policy"]==policy} for policy in POLICIES}
    matched_ids = sorted(set.intersection(*(set(g) for g in groups.values())))
    pairs = [(groups[POLICIES[0]][item], groups[POLICIES[1]][item]) for item in matched_ids]
    strata = sorted(set(g["stratum"] for g in gold.values()))
    summaries = {}
    for scope in ["all"] + strata:
        use = lambda r: scope=="all" or r["stratum"]==scope
        summaries[scope] = {p:aggregate([r for r in rows if r["policy"]==p and use(r)]) for p in POLICIES}
        summaries[scope]["paired"] = paired([(a,b) for a,b in pairs if use(a)])
    def diff(field):
        return sum(b[field]-a[field] for a,b in pairs)
    differences = {f:diff(f) for f in FIELDS}
    sensitivity = []
    for c_l in [0,0.05,0.10,0.25]:
        for c_q in [0,0.25]:
            for c_u in [0,0.5]:
                value = diff("full") - c_l*diff("attempts") - c_q*diff("unnecessary_ask") - c_u*diff("unsupported")
                sensitivity.append({"lookup_cost":c_l, "unnecessary_ask_cost":c_q, "unsupported_cost":c_u,
                                    "net_total_difference":round(value,8),
                                    "net_mean_difference":round(value/len(pairs),8) if pairs else None})
    recoverable = {item for item,g in gold.items() if g["stratum"]=="recoverable"}
    grounded = None
    if recoverable and all(gold[item].get("decisive_sources") for item in recoverable):
        grounded = {}
        for p in POLICIES:
            rec = [r for r in rows if r["policy"]==p and r["id"] in recoverable]
            grounded[p] = {"n":len(rec), "decisive_source_opened":sum(r["decisive_source_opened"] for r in rec),
                           "correct_after_decisive_open":sum(r["correct_after_decisive_open"] for r in rec),
                           "correct_without_decisive_open":sum(r["primary_correct"] and not r["decisive_source_opened"] for r in rec)}
    missing = {p: sorted(set(cases)-set(groups[p])) for p in POLICIES}
    summary = {"planned_pairs":24, "matched_pairs":len(pairs), "missing":missing, "groups":summaries,
               "matched_differences":differences, "recoverable_grounding":grounded,
               "stratum_counts":dict(Counter(g["stratum"] for g in gold.values())),
               "block_pairs":{str(i):paired([(a,b) for a,b in pairs if a["block"]==i]) for i in range(4)},
               "gold_sha256":digest(key),
               "total_request_status_including_unfinished":
                   {p:dict(sorted(Counter(e["status"] for pol,e in all_events if p==pol and e["kind"]=="lookup").items())) for p in POLICIES},
               "submission_errors_including_unfinished":
                   {p:sum(p==pol and e["kind"]=="submit" and e["status"]=="error" for pol,e in all_events) for p in POLICIES},
               "lookup_only_break_even":diff("full")/diff("attempts") if diff("attempts") else None,
               "sensitivity":sensitivity}
    args.dest.mkdir(parents=True, exist_ok=True)
    (args.dest/"scores.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    if rows: write_csv(args.dest/"decisions.csv",sorted(rows,key=lambda r:(r["id"],r["policy"])))
    if all_requests: write_csv(args.dest/"lookups.csv",all_requests)
    write_csv(args.dest/"sensitivity.csv",sensitivity)
    print("Replayed",len(rows),"decisions and",len(all_requests),"actual source requests across",len(pairs),"matched tasks")


if __name__ == "__main__":
    main()
