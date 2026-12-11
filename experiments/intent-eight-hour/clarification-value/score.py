"""Score matched clarification policies, keeping judges and acquisition replicates distinct."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path


POLICIES = ("guess", "careful", "generic", "focused", "selective")
JUDGES = ("A", "B")
GRADES = ("committed", "correct", "warranted", "false_assumption", "question_applicable", "reply_sufficient")
EVENTS = ("committed", "exact_correct", "grounded_correct", "lucky_unsupported_correct",
          "false_assumption", "withheld", "asked", "applicable_question", "informative_reply")
LOWER_IS_BETTER = {"lucky_unsupported_correct", "false_assumption"}


def validate(rows):
    rows = list(rows)
    by_case = defaultdict(dict)
    for r in rows:
        case_id = (r["group"], r["case"])
        observation = (r["replicate"], r["policy"])
        if r["replicate"] not in (1, 2) or r["policy"] not in POLICIES or observation in by_case[case_id]:
            raise ValueError(f"Unexpected or repeated observation: {case_id}, {observation}")
        by_case[case_id][observation] = r
        if any(type(r[k]) is not bool for k in ("settled", "asked", "decision_grounded_before")):
            raise ValueError(f"Expected Boolean case labels: {case_id}")
        if r["decision_grounded_before"] != r["settled"]:
            raise ValueError(f"Conflicting authored initial-grounding labels: {case_id}")
        if type(r.get("question_applicable")) not in (bool, type(None)):
            raise ValueError(f"Invalid authored question applicability: {case_id}")
        if set(r["judges"]) != set(JUDGES):
            raise ValueError(f"Both judges required: {case_id}")
        for j, grade in r["judges"].items():
            for field in GRADES:
                types = (bool, type(None)) if field in ("question_applicable", "reply_sufficient") else (bool,)
                if type(grade[field]) not in types:
                    raise ValueError(f"Invalid {field}: {case_id}, {observation}, {j}")
            if not isinstance(grade["reason"], str):
                raise ValueError(f"Expected judge rationale: {case_id}, {observation}, {j}")
    required = {(rep, policy) for rep in (1, 2) for policy in POLICIES}
    if not by_case:
        raise ValueError("No matched cases")
    for case_id, case_rows in by_case.items():
        if set(case_rows) != required:
            raise ValueError(f"Incomplete policy/replicate comparison: {case_id}")
        if len({r["settled"] for r in case_rows.values()}) != 1:
            raise ValueError(f"Inconsistent case type: {case_id}")
    return rows


def derive(r, judge):
    g = r["judges"][judge]
    exact = g["committed"] and g["correct"]
    return {
        "committed": g["committed"], "exact_correct": exact, "grounded_correct": exact and g["warranted"],
        "lucky_unsupported_correct": exact and not g["warranted"], "false_assumption": g["false_assumption"],
        "withheld": not g["committed"], "asked": r["asked"],
        "applicable_question": r["asked"] and g["question_applicable"] is True,
        "informative_reply": r["asked"] and g["reply_sufficient"] is True,
    }


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def counts(rows, judge):
    totals = {f: 0 for f in EVENTS}
    for r in rows:
        for field, value in derive(r, judge).items():
            totals[field] += int(value)
    asked = totals["asked"]
    graded = [r for r in rows if r["asked"]]
    # An exchange consists of the assistant question and the user's reply.
    output = {
        "observations": len(rows), "unique_cases": len({(r["group"], r["case"]) for r in rows}),
        "groups": len({r["group"] for r in rows}), **totals,
        "initially_grounded": sum(r["decision_grounded_before"] for r in rows),
        "authored_applicable_questions": sum(r.get("question_applicable") is True for r in graded),
        "authored_applicability_graded": sum(r.get("question_applicable") is not None for r in graded),
        "judge_applicability_graded": sum(r["judges"][judge]["question_applicable"] is not None for r in graded),
        "judge_reply_sufficiency_graded": sum(r["judges"][judge]["reply_sufficient"] is not None for r in graded),
        "clarification_exchanges": asked, "additional_dialogue_turns": 2 * asked,
        "total_user_turns": len(rows) + asked, "total_dialogue_turns": 2 * (len(rows) + asked),
    }
    for endpoint in ("grounded_correct", "exact_correct"):
        output["cost_per_" + endpoint] = {
            unit: ratio(output[unit], totals[endpoint])
            for unit in ("clarification_exchanges", "additional_dialogue_turns", "total_user_turns", "total_dialogue_turns")
        }
    return output


def comparison(rows, test, base, judge):
    outcomes = defaultdict(dict)
    for r in rows:
        if r["policy"] in (test, base):
            outcomes[r["group"], r["case"], r["replicate"]][r["policy"]] = derive(r, judge)
    output = {"matched_observations": len(outcomes)}
    for event in EVENTS:
        grid = Counter((p[test][event], p[base][event]) for p in outcomes.values())
        added, removed = grid[True, False], grid[False, True]
        output[event] = {"newly_present": added, "newly_absent": removed,
                         "gains": removed if event in LOWER_IS_BETTER else added,
                         "losses": added if event in LOWER_IS_BETTER else removed,
                         "ties": grid[True, True] + grid[False, False],
                         "ties_both_present": grid[True, True], "ties_both_absent": grid[False, False]}
    g, a = output["grounded_correct"], output["asked"]
    output["net_grounded_correct_per_net_question"] = ratio(g["newly_present"] - g["newly_absent"],
                                                             a["newly_present"] - a["newly_absent"])
    return output


def strata(rows):
    return {"overall": rows, "ambiguous": [r for r in rows if not r["settled"]],
            "settled": [r for r in rows if r["settled"]]}


def ranking(cards):
    levels = defaultdict(list)
    for policy, card in cards.items():
        levels[card["grounded_correct"]].append(policy)
    return [{"grounded_correct": n, "policies_tied": levels[n]} for n in sorted(levels, reverse=True)]


def score_stratum(rows, judge):
    cards = {p: counts([r for r in rows if r["policy"] == p], judge) for p in POLICIES}
    return {
        "policies": cards, "grounded_correct_ranking": ranking(cards),
        "paired": {test + "_vs_" + base: comparison(rows, test, base, judge)
                   for base, test in combinations(POLICIES, 2)},
    }


def twinning(rows, judge):
    """Keep twins within acquisition replicate, and expose each member's result."""
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["replicate"], r["group"], r["policy"]].append(r)
    result = []
    for (rep, group, policy), members in sorted(grouped.items()):
        cases = {r["case"]: {"settled": r["settled"], **derive(r, judge)} for r in members}
        strata_results = {}
        for name, subset in strata(members).items():
            if not subset:
                continue
            per_case = [cases[r["case"]] for r in subset]
            strata_results[name] = {
                "case_ids": sorted(r["case"] for r in subset), "case_count": len(subset),
                "exactly_two_members": len(subset) == 2,
                "all_grounded_correct": all(c["grounded_correct"] for c in per_case),
                "all_exact_correct": all(c["exact_correct"] for c in per_case),
                "any_false_assumption": any(c["false_assumption"] for c in per_case),
            }
        result.append({"group": group, "replicate": rep, "policy": policy,
                       "members": cases, "joint_by_case_type": strata_results})
    return result


def replicate_agreement(rows, judge):
    by_case = defaultdict(dict)
    for row in rows:
        by_case[row["group"], row["case"], row["policy"]][row["replicate"]] = derive(row, judge)
    result = {}
    for policy in POLICIES:
        subset = [p for (_, _, name), p in by_case.items() if name == policy]
        grid = Counter((p[1]["grounded_correct"], p[2]["grounded_correct"]) for p in subset)
        result[policy] = {"cases": len(subset), "both_grounded_correct": grid[True, True],
                          "neither_grounded_correct": grid[False, False], "only_first": grid[True, False],
                          "only_second": grid[False, True]}
    return result


def judge_agreement(rows):
    fields = (*GRADES, "grounded_correct")
    total = {f: Counter() for f in fields}
    differences = []
    for row in rows:
        a, b = (dict(row["judges"][j], grounded_correct=derive(row, j)["grounded_correct"]) for j in JUDGES)
        diff = []
        for field in fields:
            if a[field] is None and b[field] is None:
                total[field]["both_ungraded"] += 1
            elif a[field] == b[field]:
                total[field]["agree"] += 1
            else:
                total[field]["disagree"] += 1
                diff.append(field)
        if diff:
            differences.append({"differing_fields": diff, "row": row})
    return {
        "labels": {f: {k: c[k] for k in ("agree", "disagree", "both_ungraded")} for f, c in total.items()},
        "answers_with_any_disagreement": len(differences), "disagreements": differences,
    }


def compare_rankings(panels):
    report = {}
    for name in ("replicate_1", "replicate_2", "pooled_replicates"):
        report[name] = {}
        for stratum in ("overall", "ambiguous", "settled"):
            cards = [panels[j][name][stratum]["policies"] for j in JUDGES]
            differences = []
            for left, right in combinations(POLICIES, 2):
                margins = [card[left]["grounded_correct"] - card[right]["grounded_correct"] for card in cards]
                directions = [(v > 0) - (v < 0) for v in margins]
                if directions[0] != directions[1]:
                    differences.append({"policies": [left, right], "A_margin": margins[0], "B_margin": margins[1]})
            report[name][stratum] = {"pair_comparisons": 10, "agree": 10 - len(differences),
                                     "disagree": len(differences), "differences": differences}
    return report


def summarize(rows):
    rows = validate(rows)
    panels = {}
    for judge in JUDGES:
        panels[judge] = {}
        for name, subset in (("replicate_1", [r for r in rows if r["replicate"] == 1]),
                             ("replicate_2", [r for r in rows if r["replicate"] == 2]),
                             ("pooled_replicates", rows)):
            panels[judge][name] = {s: score_stratum(v, judge) for s, v in strata(subset).items()}
        panels[judge]["group_members_and_joint_results"] = twinning(rows, judge)
        panels[judge]["grounded_correct_replicate_stability"] = replicate_agreement(rows, judge)
    return {
        "method": {
            "unit": "A case within an authored group, policy and acquisition replicate. Pooled counts duplicate situations. A selective policy can reuse another policy's trajectory. Two judges score the same reader answers.",
            "events": "Exact correctness requires a committed correct target decision. Grounded correctness also requires visible warrant. Lucky correctness is an exact correct decision without warrant. Withholding means no committed decision.",
            "cost": "An asked clarification adds one exchange, one user turn and two dialogue turns. Initial request and final reader answer supply two dialogue turns per observation. A zero denominator yields a null ratio.",
            "pairs": "Pairs compare the named policy to the one after vs. For false assumptions and lucky unsupported correctness, a gain removes the event. For all other events a gain adds the event. An increase in withholding or asking alone has no implied utility.",
            "rank": "Rank on grounded-correct count within the same subset. Equal counts remain tied. Between-panel agreement compares the direction of all ten policy pairs.",
            "twins": "Joint results keep group members and replicates together. An all-members result describes both twins only when the subset contains exactly two members. Each member's outcomes are retained.",
        },
        "panels": panels, "judge_grade_agreement": judge_agreement(rows),
        "policy_ranking_agreement": compare_rankings(panels),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graded_jsonl", type=Path, help="One linked reader observation per JSON line")
    args = parser.parse_args()
    print(json.dumps(summarize(json.loads(line) for line in args.graded_jsonl.read_text(encoding="utf-8").splitlines()),
                     indent=2, sort_keys=True, ensure_ascii=False))
