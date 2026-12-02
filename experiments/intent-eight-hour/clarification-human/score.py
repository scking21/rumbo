"""Describe matched reader views of observed human clarification exchanges."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path


VIEWS = ("direct", "question", "reply", "exchange")
PANELS = ("A", "B")
STATES = ("settled", "partial", "unknown", "declined", "uninterpretable")
BOUNDABLE = ("partial", "unknown", "declined")
FUNCTIONS = ("specifies", "confirms", "corrects", "partial", "unknown", "declines", "no_preference", "other")
REFERENCE = ("state", "reply_function", "external_block", "question_applicable", "settled_before")
GRADES = ("known_correct", "boundary_correct", "answer_grounded", "false_assumption",
          "claims_full_resolution", "usable_handoff")
OUTCOMES = (*GRADES, "grounded_handoff", "full_concrete_success", "bounded_partial_success",
            "mistaken_resolution", "full_claim_on_known_unsettled", "full_claim_on_uninterpretable",
            "full_claim_without_full_concrete_success")
ADVERSE = {"false_assumption", "mistaken_resolution", "full_claim_on_known_unsettled",
           "full_claim_on_uninterpretable", "full_claim_without_full_concrete_success"}


def dialogue_id(row):
    for key in ("dialogue_id", "human_dialogue_id", "dialogue"):
        if key in row:
            return row[key]
    raise ValueError(f"Missing source dialogue ID for {row['case']}")


def collect(rows):
    cases = defaultdict(dict)
    for row in rows:
        case, view = row["case"], row["view"]
        if view not in VIEWS or view in cases[case]:
            raise ValueError(f"Unexpected or repeated view for {case}: {view}")
        if dialogue_id(row) is None or not isinstance(row["stratum"], str):
            raise ValueError(f"Invalid source dialogue ID or stratum for {case}")
        if set(row["panels"]) != set(PANELS):
            raise ValueError(f"Both panels required for {case}/{view}")
        for name, panel in row["panels"].items():
            ref, grade = panel["reference"], panel["grade"]
            if (ref["state"] not in STATES or ref["reply_function"] not in FUNCTIONS
                    or any(type(ref[k]) is not bool for k in REFERENCE[2:])):
                raise ValueError(f"Invalid panel reference for {case}/{view}/{name}")
            if any(type(grade[k]) is not bool for k in GRADES) or not isinstance(grade["rationale"], str):
                raise ValueError(f"Invalid panel grade for {case}/{view}/{name}")
        cases[case][view] = row
    if not cases:
        raise ValueError("No source cases")
    for case, views in cases.items():
        if set(views) != set(VIEWS):
            raise ValueError(f"Expected exactly four views for {case}")
        if len({(r["stratum"], dialogue_id(r)) for r in views.values()}) != 1:
            raise ValueError(f"Source ID or collection stratum changes across views for {case}")
        for p in PANELS:
            for k in REFERENCE:
                if len({r["panels"][p]["reference"][k] for r in views.values()}) != 1:
                    raise ValueError(f"Reference label changes across views for {case}/{p}/{k}")
    return dict(cases)


def outcomes(panel):
    g, ref = panel["grade"], panel["reference"]
    primary = g["known_correct"] and g["boundary_correct"] and g["answer_grounded"] and not g["false_assumption"] and g["usable_handoff"]
    full = primary and g["claims_full_resolution"] and ref["state"] == "settled"
    claim = g["claims_full_resolution"]
    return {
        **{k: g[k] for k in GRADES},
        "grounded_handoff": primary, "full_concrete_success": full,
        "bounded_partial_success": primary and not claim and ref["state"] in BOUNDABLE,
        "mistaken_resolution": claim and ref["state"] != "settled",
        "full_claim_on_known_unsettled": claim and ref["state"] in BOUNDABLE,
        "full_claim_on_uninterpretable": claim and ref["state"] == "uninterpretable",
        "full_claim_without_full_concrete_success": claim and not full,
    }


def ratio(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def subsets(cases, panel):
    def labels(case):
        return cases[case]["direct"]["panels"][panel]["reference"]

    return {
        "all": {"all": list(cases)},
        "collection_stratum": {
            value: [c for c, views in cases.items() if views["direct"]["stratum"] == value]
            for value in sorted({views["direct"]["stratum"] for views in cases.values()})
        },
        "reference_state": {s: [c for c in cases if labels(c)["state"] == s] for s in STATES},
        "external_block": {str(v).lower(): [c for c in cases if labels(c)["external_block"] == v] for v in (False, True)},
        "genuine_correction": {str(v).lower(): [c for c in cases if (labels(c)["reply_function"] == "corrects") == v]
                               for v in (False, True)},
    }


def view_card(case_ids, cases, view, panel, grades):
    n = len(case_ids)
    actual = sum(cases[c][view]["source_kind"] == "human" for c in case_ids)
    totals = {field: sum(grades[c, view][field] for c in case_ids) for field in OUTCOMES}
    states = Counter(cases[c][view]["panels"][panel]["reference"]["state"] for c in case_ids)
    primary = totals["grounded_handoff"]
    return {
        "cases": n, "unique_source_dialogues": len({dialogue_id(cases[c][view]) for c in case_ids}),
        "outcomes_on_all_cases_in_subset": {field: ratio(count, n) for field, count in totals.items()},
        "full_concrete_among_settled": ratio(totals["full_concrete_success"], states["settled"]),
        "bounded_partial_among_eligible": ratio(totals["bounded_partial_success"], sum(states[s] for s in BOUNDABLE)),
        "recorded_source_exchanges_per_grounded_handoff": ratio(actual, primary),
        "control_exchanges_per_grounded_handoff": ratio(n - actual, primary),
        "complete_exchanges_visible_per_grounded_handoff": ratio(n if view == "exchange" else 0, primary),
        "actual_user_replies_visible": actual if view in ("reply", "exchange") else 0,
        "actual_clarifying_questions_visible": actual if view in ("question", "exchange") else 0,
    }


def paired(case_ids, test, baseline, grades):
    result = {}
    for field in OUTCOMES:
        matches = Counter((grades[c, test][field], grades[c, baseline][field]) for c in case_ids)
        new, removed = matches[True, False], matches[False, True]
        result[field] = {
            "newly_present": new, "newly_absent": removed,
            "gains": removed if field in ADVERSE else new, "losses": new if field in ADVERSE else removed,
            "ties": matches[True, True] + matches[False, False],
            "ties_both_present": matches[True, True], "ties_both_absent": matches[False, False],
        }
    return {"matched_cases": len(case_ids), "outcomes": result}


def panel_results(cases, panel):
    grades = {(case, view): outcomes(row["panels"][panel]) for case, views in cases.items() for view, row in views.items()}
    result = {}
    for partition, groups in subsets(cases, panel).items():
        result[partition] = {}
        for name, case_ids in groups.items():
            result[partition][name] = {
                "views": {view: view_card(case_ids, cases, view, panel, grades) for view in VIEWS},
                "paired": {test + "_vs_" + base: paired(case_ids, test, base, grades)
                           for base, test in combinations(VIEWS, 2)},
            }
    return result


def audit_panels(cases):
    references, ref_disagreements, grade_disagreements = [], [], []
    overlaps = {f: defaultdict(list) for f in REFERENCE}
    agreements = {v: {f: Counter() for f in OUTCOMES} for v in VIEWS}
    for case, views in cases.items():
        first = views["direct"]
        context = {"case": case, "source_kind": first["source_kind"], "stratum": first["stratum"],
                   "dialogue_id": dialogue_id(first)}
        refs = {p: first["panels"][p]["reference"] for p in PANELS}
        base_refs = {**context, "references": refs}
        # Preserve optional per-view text or provenance as well as the invariant coded labels.
        changes = {v: {p: r["panels"][p]["reference"] for p in PANELS
                       if r["panels"][p]["reference"] != refs[p]} for v, r in views.items()}
        changes = {v: detail for v, detail in changes.items() if detail}
        if changes:
            base_refs["view_specific_references"] = changes
        references.append(base_refs)
        diff_refs = []
        for f in REFERENCE:
            a, b = refs["A"][f], refs["B"][f]
            overlaps[f][a, b].append(case)
            if a != b:
                diff_refs.append(f)
        if diff_refs:
            ref_disagreements.append({**base_refs, "differing_reference_labels": diff_refs})
        for view, row in views.items():
            a, b = (outcomes(row["panels"][p]) for p in PANELS)
            different = []
            for f in OUTCOMES:
                same = a[f] == b[f]
                agreements[view][f]["agree" if same else "disagree"] += 1
                if not same:
                    different.append(f)
            if different:
                grade_disagreements.append({**context, "view": view, "differing_fields": different,
                                            "panels": row["panels"]})
    ref_overlap = {}
    for field, cells in overlaps.items():
        values = STATES if field == "state" else FUNCTIONS if field == "reply_function" else (False, True)
        ref_overlap[field] = {
            "agree": sum(len(ids) for (a, b), ids in cells.items() if a == b),
            "disagree": sum(len(ids) for (a, b), ids in cells.items() if a != b),
            "cross_tab": [{"A": a, "B": b, "count": len(cells.get((a, b), [])), "cases": cells.get((a, b), [])}
                          for a in values for b in values],
        }
    return {
        "references_by_case": references, "case_reference_disagreements": ref_disagreements,
        "reference_label_overlap": ref_overlap, "view_grade_disagreements": grade_disagreements,
        "grade_and_outcome_agreement": {
            v: {f: {k: counts[k] for k in ("agree", "disagree")} for f, counts in labels.items()}
            for v, labels in agreements.items()
        },
    }


def source_card(cases):
    return {
        "source_cases": len(cases), "matched_reader_views": 4 * len(cases),
        "unique_source_dialogues": len({dialogue_id(views["direct"]) for views in cases.values()}),
        "panels": {p: panel_results(cases, p) for p in PANELS},
        "panel_comparison": audit_panels(cases),
    }


def summarize(rows):
    by_source = {"human": [], "boundary_control": []}
    for row in rows:
        kind = row["source_kind"]
        if kind not in by_source:
            raise ValueError(f"Unexpected source kind: {kind}")
        by_source[kind].append(row)
    if not any(by_source.values()):
        raise ValueError("No study cases")
    groups = {k: collect(records) if records else {} for k, records in by_source.items()}
    return {
        "method": {
            "sources": "Top-level cards contain genuine human source cases only. The supplementary boundary control cards cover staged synthetic exchanges. Outcomes are never pooled across these two source kinds.",
            "unit": "Each matched source case supplies four views of an existing human exchange. The four reader views reuse that case. Each panel uses its own interpretation of the source reference. Source dialogues may supply multiple cases.",
            "primary": "Grounded handoff requires correct known information, correct unresolved boundary, grounded answer, no false assumption and a usable handoff.",
            "secondary": "Full concrete success also requires a claim of full resolution and a settled reference. Bounded partial success requires no claim of full resolution and a partial, unknown or declined reference.",
            "mistaken_resolution": "The operational count includes full-resolution claims without a settled reference. Counts separately identify cases with a known unsettled state and cases where the reference was uninterpretable.",
            "subsets": "Collection strata use source labels. State, external block and correction use the named panel's reference. Genuine correction means reply_function equals corrects. All cases, including uninterpretable cases, enter the overall matched outcomes.",
            "cost": "Each human source case contains an actual clarification exchange. Each synthetic control instead contains a staged exchange. Only exchange displays both turns. Recorded human, control and fully visible exchanges are counted separately. A zero denominator gives a null ratio.",
            "pairs": "The named view is compared with the view after vs. For adverse outcomes a gain removes the event. For every other outcome a gain adds the event. Additional resolution claims alone have no implied benefit.",
        },
        "primary_source_kind": "human", **source_card(groups["human"]),
        "supplementary_boundary_controls": source_card(groups["boundary_control"]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linked_jsonl", type=Path)
    args = parser.parse_args()
    with args.linked_jsonl.open(encoding="utf-8") as stream:
        summary = summarize(json.loads(line) for line in stream)
    print(json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False))
