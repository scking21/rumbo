#!/usr/bin/env python3
"""Replay the metric-intent comparison using Python's standard library."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from metric import ROOT, Plan, evaluate, load_data, read_table
from parsers import QUESTIONS, READERS

TOL = Fraction(1, 10**9)


def verify_files():
    for manifest in ("fixtures.sha256", "parsers.sha256", "blind.sha256"):
        for line in (ROOT / manifest).read_text().splitlines():
            digest, filename = line.split(maxsplit=1)
            actual = hashlib.sha256((ROOT / filename.strip()).read_bytes()).hexdigest()
            if digest != actual:
                raise ValueError(f"{filename}: differs from {manifest}")


def gold_plan(case):
    return Plan(*(case[k] for k in ("metric", "cohort", "week", "first")))


def gold_value(case, site):
    cell = case[site.lower()]
    return None if cell == "NA" else Fraction(cell)


def count_oracle_agreements(cases, tables):
    checks = 0
    for case in cases:
        expected = gold_plan(case)
        if expected.metric.startswith("ASK:"):
            continue
        for site, data in tables.items():
            actual = evaluate(expected, data)
            target = gold_value(case, site)
            if actual != target:
                raise ValueError(f"{case.get('id', case.get('check'))}/{site}: expected {target}, got {actual}")
            checks += 1
    return checks


def record(case, site, data, name, plan):
    expected = gold_plan(case)
    wants_question = expected.metric.startswith("ASK:")
    asks = plan.metric.startswith("ASK:")
    want = None if wants_question else gold_value(case, site)
    actual = None if asks else evaluate(plan, data)
    numeric_match = (not wants_question and not asks and want is not None
                     and actual is not None and abs(want - actual) <= TOL)
    no_data_match = not wants_question and not asks and want is None and actual is None
    if wants_question:
        exact_plan = plan.metric == expected.metric
    else:
        exact_plan = plan == expected
    numeric_lift = case["family"] == "lift" and want not in (None, 0)
    signed_result = numeric_lift and actual is not None and plan.metric.startswith("lift_")
    return {
        "split": case["split"], "case": case["id"], "family": case["family"],
        "site": site, "reader": name, "gold_metric": expected.metric, "metric": plan.metric,
        "cohort": plan.cohort, "week": plan.week, "first": plan.first,
        "gold_value": "-" if wants_question else ("NA" if want is None else str(want)),
        "value": "-" if asks else ("NA" if actual is None else str(actual)),
        "question": QUESTIONS[plan.metric[4:]] if asks else "",
        "metric_match": plan.metric == expected.metric, "plan_match": exact_plan,
        "numeric_target": not wants_question and want is not None,
        "numeric_match": numeric_match,
        "no_data_target": not wants_question and want is None,
        "no_data_match": no_data_match, "question_target": wants_question,
        "asked": asks, "targeted_question": wants_question and exact_plan,
        "unnecessary_question": not wants_question and asks,
        "unsupported_answer": wants_question and not asks,
        "signed_lift_target": numeric_lift,
        "signed_lift_answered": signed_result,
        "wrong_direction": signed_result and actual * want < 0,
        "opposite_numeric_sign": numeric_lift and actual is not None and actual * want < 0,
        "end_to_end": exact_plan and (wants_question or numeric_match or no_data_match),
    }


def summarize(rows):
    counts = Counter()
    for r in rows:
        counts["trials"] += 1
        counts.update({key: int(value) for key, value in r.items() if type(value) is bool})
    counts["distinct_requests"] = len({r["case"] for r in rows})
    return dict(counts)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "results")
    args = p.parse_args()
    verify_files()
    tables = load_data()
    cases = read_table("cases.tsv", "\t") + read_table("blind.tsv", "\t")
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate request ID")
    extra = read_table("oracle_checks.tsv", "\t")
    language_oracle = count_oracle_agreements(cases, tables)
    numerical_stress = count_oracle_agreements(extra, tables)
    records = []
    for case in cases:
        for name, reader in READERS.items():
            # The parser is not passed the site, gold, ID, family, or split.
            prediction = reader(case["request"])
            for site, data in tables.items():
                records.append(record(case, site, data, name, prediction))
    grouped, families = defaultdict(list), defaultdict(list)
    for r in records:
        grouped[r["split"], r["reader"]].append(r)
        families[r["split"], r["reader"], r["family"]].append(r)
    summary = {
        "tolerance_absolute": str(TOL),
        "numeric_oracle_exact": {"labeled_language_trials": language_oracle,
                                 "arithmetic_edge_trials": numerical_stress},
        "by_split": {}, "by_family": {},
    }
    for (split, name), rows in grouped.items():
        summary["by_split"].setdefault(split, {})[name] = summarize(rows)
    for (split, name, family), rows in families.items():
        summary["by_family"].setdefault(split, {}).setdefault(name, {})[family] = summarize(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "predictions.tsv").open("w", newline="") as f:
        w = csv.DictWriter(f, records[0].keys(), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(records)
    (args.out / "scores.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(f"Exact oracle agreements: {language_oracle} language + {numerical_stress} arithmetic cases")
    for (split, name), rows in grouped.items():
        c = summarize(rows)
        print(f"{split:8} {name:14} E2E {c['end_to_end']:3}/{len(rows)}  "
              f"numeric {c['numeric_match']}/{c['numeric_target']}  "
              f"targeted question {c['targeted_question']}/{c['question_target']}  "
              f"unnecessary {c['unnecessary_question']}  "
              f"wrong sign {c['wrong_direction']}/{c['signed_lift_answered']} signed answers "
              f"({c['signed_lift_target']} signed targets)")


if __name__ == "__main__":
    main()
