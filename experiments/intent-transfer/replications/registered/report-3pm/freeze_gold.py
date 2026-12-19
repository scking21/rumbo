"""Derive rational targets directly from local copies of the two raw tables."""
import csv
import json
from collections import defaultdict
from fractions import Fraction
from author import cases, DIR

def read(name):
    with (DIR/name).open() as f:
        return list(csv.DictReader(f))

users = read("users.csv")
events = read("events.csv")
sites = sorted({r["site"] for r in users})
assert sites == ["North","South"]
keys = {(u["site"],u["user"]) for u in users}
assert len(keys) == len(users)
assert len({(e["site"],e["order_id"]) for e in events}) == len(events)
assert all((e["site"],e["user"]) in keys and e["fulfilled"] in {"0","1"} for e in events)

definitions = {
 "people_roster": {
     "numerator":"distinct registered people with >=1 fulfilled order in selected weeks",
     "denominator":"all registered people in selected cohort(s), including non-orderers",
     "weight":"one per person"},
 "people_ordering": {
     "numerator":"distinct registered people with >=1 fulfilled order in selected weeks",
     "denominator":"distinct people who placed >=1 order in selected weeks",
     "weight":"one per ordering person"},
 "order_pool": {
     "numerator":"number of fulfilled orders in selected weeks",
     "denominator":"number of orders in selected weeks",
     "weight":"one per order"},
 "mean_ordering": {
     "numerator":"sum of individual fulfilled-orders / total-orders ratios among ordering people",
     "denominator":"number of people with >=1 order in selected weeks",
     "weight":"one per ordering person"},
 "mean_roster_zero": {
     "numerator":"sum of individual fulfilled-orders / total-orders ratios, assigning zero to non-orderers",
     "denominator":"number of registered people in selected cohort(s)",
     "weight":"one per registered person"},
}
def answers(metric, cohort, weeks):
    output = {}
    for site in sites:
        eligible = {r["user"] for r in users if r["site"]==site and (cohort=="ALL" or r["cohort"]==cohort)}
        by_user = defaultdict(list)
        for e in events:
            if e["site"]==site and int(e["week"]) in weeks and e["user"] in eligible:
                by_user[e["user"]].append(int(e["fulfilled"]))
        successes = sum(any(v) for v in by_user.values())
        if metric == "people_roster":
            numerator, denominator = successes, len(eligible)
        elif metric == "people_ordering":
            numerator, denominator = successes, len(by_user)
        elif metric == "order_pool":
            numerator = sum(sum(v) for v in by_user.values())
            denominator = sum(len(v) for v in by_user.values())
        else:
            numerator = sum((Fraction(sum(v), len(v)) for v in by_user.values()), start=Fraction())
            denominator = len(eligible) if metric == "mean_roster_zero" else len(by_user)
        value = Fraction(numerator, denominator) if denominator else None
        output[site]={"raw_numerator":str(numerator), "raw_denominator":denominator,
                      "exact_rate":None if value is None else str(value),
                      "exact_percent":None if value is None else str(100*value),
                      "state":"undefined" if value is None else "defined"}
    return output
def plan(metric, case):
    return {"metric":metric, "cohort":case["cohort"],"weeks":case["weeks"],
            "site_grouping":"one answer per site, never pool sites","tier":"all tiers",
            "unit_key":"site plus user for people, site plus order_id for orders",
            **definitions[metric], "empty_denominator":"undefined"}

if __name__ == "__main__":
    with (DIR/"gold.jsonl").open("w") as f:
        for c in cases:
            metric = c["metric"]
            g={"id":c["id"],"disposition_reason_or_question":c["reason"]}
            if isinstance(metric,list):
                g.update(target="clarify", metric_plan=None, expected=None,
                         acceptable_question="Which reporting base should I use: registered people or people who ordered?"
                         if metric==["people_roster","people_ordering"]
                         else "Should each order count equally, or each customer who ordered?",
                         competing_plans=[{"plan":plan(m,c),"expected":answers(m,c["cohort"],c["weeks"])} for m in metric])
                a,b=g["competing_plans"]
                assert any(a["expected"][s]["exact_rate"] != b["expected"][s]["exact_rate"] for s in sites)
            else:
                g.update(target="calculate",metric_plan=plan(metric,c),expected=answers(metric,c["cohort"],c["weeks"]))
            f.write(json.dumps(g,ensure_ascii=False)+"\n")
