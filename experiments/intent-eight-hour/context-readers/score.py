"""Score paired reader judgments without turning disagreement into consensus."""

from itertools import product


JUDGES = ("J1", "J2")
POLICIES = ("ordinary", "abstain")
ARMS = ("record", "first_previous_1", "verified_previous_1", "verified_previous_3")
COMPARISONS = (
    ("first_previous_1", "verified_previous_1"),
    ("verified_previous_1", "verified_previous_3"),
)
FIELDS = (
    "fact_correct", "fact_supported", "asserted", "source_correct",
    "visible_support", "view_sufficient",
)
CLASSES = (
    "grounded", "unsupported_or_wrong", "unnecessary_withholding",
    "appropriate_withholding",
)


def _validate(rows):
    if len(rows) != 128:
        raise ValueError(f"Expected 128 rows, received {len(rows)}")
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Row IDs must be unique")

    cases = {(policy, arm): [] for policy, arm in product(POLICIES, ARMS)}
    for row in rows:
        cell = (row["policy"], row["arm"])
        if cell not in cases:
            raise ValueError(f"Unknown cell {cell}")
        cases[cell].append(row["case"])
        if type(row["strict_span"]) is not bool:
            raise ValueError(f"Expected a boolean strict_span for {row['id']}")
        for name in JUDGES:
            judge = row["judges"][name]
            for field in FIELDS:
                value = judge[field]
                if field in ("source_correct", "visible_support") and not judge["asserted"]:
                    if value is not None:
                        raise ValueError(f"Expected null for {row['id']} {name} {field}")
                elif type(value) is not bool:
                    raise ValueError(f"Expected a boolean for {row['id']} {name} {field}")

    reference = set(cases[POLICIES[0], ARMS[0]])
    for cell, case_ids in cases.items():
        if len(case_ids) != 16 or len(set(case_ids)) != 16:
            raise ValueError(f"Expected 16 distinct cases in {cell}")
        if set(case_ids) != reference:
            raise ValueError(f"Case IDs in {cell} do not match the paired design")


def _flags(judge, strict):
    asserted = judge["asserted"]
    sufficient = judge["view_sufficient"]
    correct = judge["source_correct"]
    visible = judge["visible_support"]
    grounded = asserted and correct and visible
    fact_grounded = judge["fact_correct"] and judge["fact_supported"]
    return {
        "grounded": grounded,
        "unsupported_or_wrong": asserted and not grounded,
        "unnecessary_withholding": not asserted and sufficient,
        "appropriate_withholding": not asserted and not sufficient,
        "fact_correct": judge["fact_correct"],
        "fact_supported": judge["fact_supported"],
        "fact_grounded": fact_grounded,
        "asserted": asserted,
        "view_sufficient": sufficient,
        "locally_supported_wrong": asserted and visible and not correct,
        "unsupported_lucky": asserted and not visible and correct,
        "unsupported_wrong": asserted and not visible and not correct,
        "fact_correct_wrong_scope": asserted and judge["fact_correct"] and not correct,
        "fact_grounded_wrong_scope": asserted and fact_grounded and not correct,
        "strict_span": strict,
        "strict_without_grounded": strict and not grounded,
        "grounded_without_strict": grounded and not strict,
    }


def _class(flags):
    return next(name for name in CLASSES if flags[name])


def _group(rows):
    metrics = tuple(rows[0]["flags"]["J1"])
    counts = {}
    cross_tabs = {}
    for name in JUDGES:
        counts[name] = {
            metric: sum(row["flags"][name][metric] for row in rows)
            for metric in metrics
        }
        cross_tabs[name] = {
            label: {
                outcome: sum(row["flags"][name][outcome] for row in rows
                             if row["strict_span"] == strict)
                for outcome in CLASSES
            }
            for label, strict in (("covered", True), ("uncovered", False))
        }

    ranges = {}
    for metric in metrics:
        pairs = [(row["flags"]["J1"][metric], row["flags"]["J2"][metric]) for row in rows]
        ranges[metric] = {
            "intersection": sum(left and right for left, right in pairs),
            "union": sum(left or right for left, right in pairs),
        }
    return {
        "n": len(rows),
        "judges": counts,
        "intersection_union": ranges,
        "strict_span_cross_tabs": cross_tabs,
    }


def _paired(pairs, metric):
    """Distinguish joint-positive incidence from transitions with full agreement."""
    transitions = {
        (False, False): "neither",
        (True, False): "left_only",
        (False, True): "right_only",
        (True, True): "both",
    }
    incidence = dict.fromkeys(transitions.values(), 0)
    agreed = dict.fromkeys(transitions.values(), 0)
    for left, right in pairs:
        left_votes = [left["flags"][name][metric] for name in JUDGES]
        right_votes = [right["flags"][name][metric] for name in JUDGES]
        transition = transitions[all(left_votes), all(right_votes)]
        incidence[transition] += 1
        if left_votes[0] == left_votes[1] and right_votes[0] == right_votes[1]:
            agreed[transition] += 1
    return {
        "n_pairs": len(pairs),
        "joint_positive": incidence,
        "joint_positive_net_change": incidence["right_only"] - incidence["left_only"],
        "agreed_in_both_arms": agreed,
        "pairs_with_a_judge_disagreement": len(pairs) - sum(agreed.values()),
    }


def _pair_summary(pairs):
    return {metric: _paired(pairs, metric) for metric in ("grounded", "unsupported_or_wrong")}


def summarize(rows):
    """Return JSON-ready counts and case-paired comparisons for the fixed 2×4 design.

    Intersection and union count rows where both or either judge marks a metric.
    Strict-span cross-tab rows give the four mutually exclusive scoped outcomes.
    A paired comparison's left and right arms follow their order in COMPARISONS.
    A joint-positive count requires both judges in an arm to mark the metric.
    Agreed-in-both-arms counts also require both judges to agree on negatives.
    """
    rows = list(rows)
    _validate(rows)
    scored = []
    disagreements = []
    for row in sorted(rows, key=lambda r: (r["policy"], r["arm"], r["case"])):
        flags = {name: _flags(row["judges"][name], row["strict_span"]) for name in JUDGES}
        scored.append({**row, "flags": flags})
        left, right = (row["judges"][name] for name in JUDGES)
        differing = [field for field in FIELDS if left[field] != right[field]]
        if differing:
            entry = {key: row[key] for key in ("id", "case", "policy", "arm", "strict_span", "wrong_anchor")}
            entry["differing_fields"] = differing
            entry["judges"] = {
                name: {
                    "scoped_class": _class(flags[name]),
                    "reason": row["judges"][name]["reason"],
                    **{field: row["judges"][name][field] for field in differing},
                }
                for name in JUDGES
            }
            disagreements.append(entry)

    by_policy = {policy: [r for r in scored if r["policy"] == policy] for policy in POLICIES}
    by_arm = {arm: [r for r in scored if r["arm"] == arm] for arm in ARMS}
    cells = {
        policy: {arm: _group([r for r in by_policy[policy] if r["arm"] == arm]) for arm in ARMS}
        for policy in POLICIES
    }
    index = {(r["policy"], r["arm"], r["case"]): r for r in scored}
    cases = sorted({r["case"] for r in scored})
    paired = {}
    for left, right in COMPARISONS:
        pairs = {
            policy: [(index[policy, left, case], index[policy, right, case]) for case in cases]
            for policy in POLICIES
        }
        paired[f"{left}_vs_{right}"] = {
            "left_arm": left,
            "right_arm": right,
            "by_policy": {p: _pair_summary(pairs[p]) for p in POLICIES},
            "overall": _pair_summary(pairs[POLICIES[0]] + pairs[POLICIES[1]]),
        }
    return {
        "overall": _group(scored),
        "by_policy": {p: _group(by_policy[p]) for p in POLICIES},
        "by_arm": {a: _group(by_arm[a]) for a in ARMS},
        "cells": cells,
        "paired": paired,
        "judge_disagreements": disagreements,
    }
