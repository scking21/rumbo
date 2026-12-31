"""Recompute outcomes from the frozen per-ID ledger with the standard library."""
import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from prepare import HERE, stable_json

METHODS = ("single", "top2", "global", "scoped")


def exact(row, method):
    return Counter(row["predictions"][method]) == Counter(row["gold"])


def summarize(rows):
    summaries = {}
    for method in METHODS:
        missing = extra = omissions = additions = set_ok = instance_ok = 0
        for row in rows:
            p, g = Counter(row["predictions"][method]), Counter(row["gold"])
            m, e = sum((g - p).values()), sum((p - g).values())
            missing += m
            extra += e
            omissions += int(m > 0)
            additions += int(e > 0)
            set_ok += set(p) == set(g)
            instance_ok += p == g
        summaries[method] = {
            "exact_type_set": set_ok, "exact_instance_multiset": instance_ok,
            "missing_instances": missing, "extra_instances": extra,
            "turns_with_omissions": omissions, "turns_with_additions": additions,
        }
    paired = {}
    for method in METHODS[:-1]:
        paired[method] = {
            "scoped_only": sum(exact(r, "scoped") and not exact(r, method) for r in rows),
            "comparator_only": sum(exact(r, method) and not exact(r, "scoped") for r in rows),
        }
    return {"turns": len(rows), "gold_instances": sum(len(r["gold"]) for r in rows),
            "methods": summaries, "paired_scoped_over": paired}


def direct_support(targets, segments):
    if not targets:
        return True
    label, target = targets[0]
    for i, (predicted_label, scope) in enumerate(segments):
        if predicted_label == label and target.casefold() in scope.casefold():
            if direct_support(targets[1:], segments[:i] + segments[i + 1:]):
                return True
    return False


def report(ledger):
    assert len({r["id"] for r in ledger}) == len(ledger)
    groups = defaultdict(list)
    for row in ledger:
        groups[row["family"]].append(row)
        if row["family"] == "official":
            groups["official/" + str(len(row["gold"]))].append(row)
            if row["reserved"]:
                groups["official/reserved"].append(row)
        elif "targets" in row:
            groups["all_controls"].append(row)
    forward = {r["source_id"]: r for r in groups["forward"]}
    backward = {r["source_id"]: r for r in groups["reversed"]}
    assert forward.keys() == backward.keys()
    order = {}
    for method in METHODS:
        order[method] = {
            "different_multiset": sum(Counter(f["predictions"][method]) != Counter(backward[k]["predictions"][method])
                                      for k, f in forward.items()),
            "forward_correct_only": sum(exact(f, method) and not exact(backward[k], method) for k, f in forward.items()),
            "reverse_correct_only": sum(not exact(f, method) and exact(backward[k], method) for k, f in forward.items()),
        }
    ellipsis = groups["shared_object"]
    support = [r["id"] for r in ellipsis if exact(r, "scoped") and direct_support(r["targets"], r["scopes"])]
    return {"groups": {k: summarize(rs) for k, rs in groups.items()}, "paired_order": order,
            "shared_object_direct_support": {"scoped_ids": support, "cases": len(ellipsis)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=HERE / "predictions.json.gz")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    with gzip.open(args.ledger, "rt", encoding="utf-8") as handle:
        stable_json(args.out, report(json.load(handle)))
