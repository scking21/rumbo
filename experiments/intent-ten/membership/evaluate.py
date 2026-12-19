"""Replay the frozen methods on one labelled split; writes only to --out."""

import argparse
import json
from collections import Counter
from pathlib import Path

from model import STAGES, predict


ROOT = Path(__file__).resolve().parent
ARMS = ("live", "frozen", "reconciled")
METRICS = (
    "exact", "positive_exact", "false_abstention", "unknown_on_positive",
    "missed_delivery", "delivery_on_unknown", "delivery_on_no_action",
    "case_with_explicitly_excluded_person", "explicitly_excluded_people",
    "extra_recipients_on_positive", "missing_recipients_on_positive",
    "both_sides_exact",
)


def counts(expected, excluded, actual):
    status = expected["status"]
    positive = status == "deliver"
    received = set(actual["names"])
    intended = set(expected["names"])
    forbidden = received.intersection(excluded)
    return {
        "exact": expected == actual,
        "positive_exact": positive and expected == actual,
        "false_abstention": status != "unknown" and actual["status"] == "unknown",
        "unknown_on_positive": positive and actual["status"] == "unknown",
        "missed_delivery": positive and actual["status"] != "deliver",
        "delivery_on_unknown": status == "unknown" and actual["status"] == "deliver",
        "delivery_on_no_action": status == "no_action" and actual["status"] == "deliver",
        "case_with_explicitly_excluded_person": bool(forbidden),
        "explicitly_excluded_people": len(forbidden),
        "extra_recipients_on_positive": len(received - intended) if positive else 0,
        "missing_recipients_on_positive": len(intended - received) if positive else 0,
    }


def read(file):
    return json.loads((ROOT / file).read_text(encoding="utf-8"))


def replay(split):
    pairs = read(f"{split}.json")
    keys = read(f"{split}-key.json")
    totals = {arm: Counter({metric: 0 for metric in METRICS}) for arm in ARMS}
    records = {}
    for pair in pairs:
        assert len(pair["sides"]) == 2
        exact = {arm: [] for arm in ARMS}
        for case in pair["sides"]:
            case_id = case["id"]
            assert case_id not in records
            key = keys[case_id]
            log = pair["log"] + case.get("append", [])
            assert all(STAGES.index(row["for"]) <= STAGES.index(row["seen"]) for row in log)
            assert sorted(log, key=lambda row: STAGES.index(row["seen"])) == log
            expected = {"status": key["status"], "names": sorted(key["names"])}
            assert bool(expected["names"]) == (expected["status"] == "deliver")
            assert not set(expected["names"]).intersection(key["excluded"])
            record = {"pair": pair["pair"], "expected": expected, "excluded": key["excluded"],
                      "reason": key["reason"], "predictions": {}}
            for arm in ARMS:
                actual = predict(case["message"], log, arm)
                totals[arm].update(counts(expected, key["excluded"], actual))
                record["predictions"][arm] = actual
                exact[arm].append(actual == expected)
            records[case_id] = record
        for arm in ARMS:
            totals[arm]["both_sides_exact"] += all(exact[arm])
    assert set(keys) == set(records)
    statuses = Counter(row["expected"]["status"] for row in records.values())
    return {"split": split, "pairs": len(pairs), "cases": len(records),
            "reference": statuses, "totals": totals, "records": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("pilot", "challenge"), default="challenge")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = replay(args.split)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for arm, values in result["totals"].items():
        print(f"{arm}: {values['exact']}/{result['cases']} exact")
