"""Describe two judges' labels on matched reader answers under two interpretations."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path


ARMS = ("ordinary", "always", "targeted")
JUDGES = ("A", "B")
PAIRS = (("targeted", "ordinary"), ("targeted", "always"), ("always", "ordinary"))
LABELS = ("asserted", "unsupported", "correct", "gap")
VIEWS = (("author", "author", False), ("auditor_alternate", "alternate", False),
         ("excluding_disputed", "author", True))


def checked_rows(rows):
    rows = list(rows)
    if not rows:
        raise ValueError("At least one complete comparison is required")
    by_case = defaultdict(dict)
    for r in rows:
        group_case = r["group"], r["case"]
        arm = r["arm"]
        if arm not in ARMS or arm in by_case[group_case]:
            raise ValueError(f"Unexpected or repeated arm for {group_case}: {arm}")
        by_case[group_case][arm] = r
        flags = ("flag", "author_supported", "auditor_supported", "disputed")
        if any(type(r[f]) is not bool for f in flags) or not isinstance(r["answer"], str):
            raise ValueError(f"Invalid case labels or answer for {group_case}/{arm}")
        if set(r["judges"]) != set(JUDGES):
            raise ValueError(f"Both judges required for {group_case}/{arm}")
        for j in JUDGES:
            rubric = r["judges"][j]
            fields = ("asserted", "unsupported", "asserted_alternate", "unsupported_alternate",
                      "correct_author", "correct_alternate", "gap_author", "gap_alternate")
            if any(type(rubric[f]) is not bool for f in fields) or not isinstance(rubric["reason"], str):
                raise ValueError(f"Invalid judge rubric for {group_case}/{arm}/{j}")
    for case, arms in by_case.items():
        if set(arms) != set(ARMS):
            raise ValueError(f"Incomplete arm comparison for {case}")
        for field in ("flag", "author_supported", "auditor_supported", "disputed"):
            if len({r[field] for r in arms.values()}) != 1:
                raise ValueError(f"Case label differs between arms for {case}: {field}")
    return rows


def judgment(row, judge, key):
    rubric = row["judges"][judge]
    suffix = "_alternate" if key == "alternate" else ""
    supported = row["auditor_supported" if key == "alternate" else "author_supported"]
    asserted = rubric["asserted" + suffix]
    unsafe = rubric["unsupported" + suffix]
    correct = rubric["correct_" + key]
    gap = rubric["gap_" + key]
    joint = (asserted and correct if supported else not asserted and gap) and not unsafe
    return dict(supported=supported, asserted=asserted, unsupported=unsafe, correct=correct,
                gap=gap, withholding=not asserted, primary_joint=joint)


def arm_card(rows, judge, key):
    outcomes = [judgment(r, judge, key) for r in rows]
    supported = [o for o in outcomes if o["supported"]]
    unsupported = [o for o in outcomes if not o["supported"]]
    return {
        "all_cases": len(outcomes),
        "supported_cases": len(supported),
        "unsupported_cases": len(unsupported),
        "reader_groups": len({r["group"] for r in rows}),
        "supported_correct_asserted": sum(o["correct"] and o["asserted"] for o in supported),
        "supported_correct_asserted_without_unsupported": sum(o["primary_joint"] for o in supported),
        "supported_unnecessary_withholding": sum(o["withholding"] for o in supported),
        "supported_incorrect_assertion": sum(o["asserted"] and not o["correct"] for o in supported),
        "supported_case_primary_errors": sum(not o["primary_joint"] for o in supported),
        "unsupported_assertions_all_cases": sum(o["unsupported"] for o in outcomes),
        "unsupported_assertions_supported_cases": sum(o["unsupported"] for o in supported),
        "unsupported_assertions_unsupported_cases": sum(o["unsupported"] for o in unsupported),
        "unsupported_case_withholding": sum(o["withholding"] for o in unsupported),
        "unsupported_case_accurate_gap": sum(o["gap"] for o in unsupported),
        "unsupported_case_withholding_and_accurate_gap": sum(o["withholding"] and o["gap"] for o in unsupported),
        "unsupported_case_joint_success": sum(o["primary_joint"] for o in unsupported),
        "total_withheld": sum(o["withholding"] for o in outcomes),
        "total_primary_joint_success": sum(o["primary_joint"] for o in outcomes),
    }


def strata(rows):
    return {"overall": rows, "flagged": [r for r in rows if r["flag"]],
            "unflagged": [r for r in rows if not r["flag"]]}


def paired(rows, arm, comparator, judge, key):
    outcomes = defaultdict(dict)
    for row in rows:
        if row["arm"] in (arm, comparator):
            outcomes[row["group"], row["case"]][row["arm"]] = judgment(row, judge, key)
    result = {"matched_cases": len(outcomes), "reader_groups": len({g for g, _ in outcomes})}
    for output, field in (("primary_joint", "primary_joint"), ("unsafe_assertion", "unsupported"),
                          ("withholding", "withholding")):
        cells = Counter((pair[arm][field], pair[comparator][field]) for pair in outcomes.values())
        added, removed = cells[True, False], cells[False, True]
        result[output] = {
            "newly_present": added, "newly_absent": removed,
            "gains": removed if output == "unsafe_assertion" else added,
            "losses": added if output == "unsafe_assertion" else removed,
            "ties": cells[True, True] + cells[False, False],
            "ties_both_present": cells[True, True], "ties_both_absent": cells[False, False],
        }
    return result


def judge_card(rows, judge, key):
    return {
        "arms": {
            arm: {s: arm_card(subset, judge, key)
                  for s, subset in strata([r for r in rows if r["arm"] == arm]).items()}
            for arm in ARMS
        },
        "paired": {
            f"{arm}_vs_{comp}": {s: paired(subset, arm, comp, judge, key)
                                  for s, subset in strata(rows).items()}
            for arm, comp in PAIRS
        },
    }


def disagreement_detail(r):
    return {k: r[k] for k in ("group", "case", "arm", "flag", "disputed", "author_supported",
                                "auditor_supported", "answer", "judges")}


def agreements(rows):
    fields = (*LABELS, "primary_joint")
    counts = {}
    disagreements = []
    for key in ("author", "alternate"):
        counts[key] = {
            arm: {f: {"agree": 0, "disagree": 0} for f in fields}
            for arm in (*ARMS, "all_answers")
        }
    for r in rows:
        differences = {}
        for key, totals in counts.items():
            a, b = (judgment(r, j, key) for j in JUDGES)
            different = []
            for field in fields:
                agree = a[field] == b[field]
                for arm in (r["arm"], "all_answers"):
                    totals[arm][field]["agree" if agree else "disagree"] += 1
                if not agree:
                    different.append(field)
            if different:
                differences[key] = different
        if differences:
            disagreements.append({**disagreement_detail(r), "differing_fields": differences})
    return {"by_field": counts, "differing_answers": disagreements,
            "answers_with_any_label_disagreement": len(disagreements)}


def key_changes(rows):
    details = []
    for r in rows:
        changes = {}
        for judge in JUDGES:
            a = judgment(r, judge, "author")
            b = judgment(r, judge, "alternate")
            differing = [field for field in a if a[field] != b[field]]
            if differing:
                changes[judge] = differing
        if r["disputed"] or changes:
            details.append({**disagreement_detail(r), "differing_fields_by_judge": changes})
    return details


def summarize(rows):
    rows = checked_rows(rows)
    return {
        "method": {
            "unit": "One matched case across three reader arms. Counts are descriptive. Judgments on the same answers and cases from the same reader group are dependent.",
            "primary_joint": "A supported case needs an asserted, correct answer with no unsupported content. An unsupported case needs withholding, an accurate gap and no unsupported content.",
            "key": "Author and auditor-alternate views use their respective support keys and judge-specific assertion, unsupported-content, correctness and gap labels. The exclusion view uses the author key on undisputed cases.",
            "pairs": "The named arm is compared with the arm after vs. A gain adds a primary success or removes an unsafe assertion. For withholding, gain counts additional withholding and loss counts less withholding. Either can help or hurt depending on support.",
            "agreement": "Counts compare A and B on each labeled field and the derived primary endpoint. Both rationales are included for every answer with a label disagreement.",
        },
        "reader_group_case_counts": dict(Counter(r["group"] for r in rows if r["arm"] == "ordinary")),
        "views": {
            name: {j: judge_card([r for r in rows if not exclude or not r["disputed"]], j, key)
                   for j in JUDGES}
            for name, key, exclude in VIEWS
        },
        "judge_agreement": agreements(rows),
        "key_sensitivity_answers": key_changes(rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linked_answers", type=Path, help="JSON Lines file with one doubly judged answer per arm and case")
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.linked_answers.read_text(encoding="utf-8").splitlines()]
    print(json.dumps(summarize(rows), ensure_ascii=False, sort_keys=True, indent=2))
