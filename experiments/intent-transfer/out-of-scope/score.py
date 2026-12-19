"""Calibrate on validation, replay held-out decisions, and calculate audit summaries."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
POLICIES = ("always", "score", "margin")


def load(directory):
    with gzip.open(directory / "scores.tsv.gz", "rt") as f:
        data = [{key: value if key == "split" else float(value) if key in ("score", "margin")
                 else int(value) for key, value in row.items()}
                for row in csv.DictReader(f, delimiter="\t")]
    with (directory / "near-domain.tsv").open() as f:
        audit = {int(row["oos_test_index"]): row for row in csv.DictReader(f, delimiter="\t")}
    with (directory / "actions.tsv").open() as f:
        actions = {int(row["id"]): row for row in csv.DictReader(f, delimiter="\t")}
    ids = set(actions)
    assert ids == set(range(150))
    assert set(audit) == set(random.Random(217).sample(range(1000), 200))
    assert {row["neighbor"] for row in audit.values()} <= {v["intent"] for v in actions.values()} | {""}
    assert {row["assessment"] for row in audit.values()} == {"adjacent", "plausibly_supported", "other"}
    expected = {"oos_val": 100, "val": 3000, "oos_test": 1000, "test": 4500}
    assert len({(r["split"], r["index"]) for r in data}) == sum(expected.values()) == len(data)
    for split, n in expected.items():
        subset = [r for r in data if r["split"] == split]
        assert {r["index"] for r in subset} == set(range(n))
        if split.startswith("oos"):
            assert {r["gold"] for r in subset} == {-1}
        else:
            assert Counter(r["gold"] for r in subset) == {i: n // 150 for i in ids}
    for r in data:
        assert r["top"] in ids and r["runner"] in ids and r["top"] != r["runner"]
        assert r["margin"] >= 0 and math.isfinite(r["score"]) and math.isfinite(r["margin"])
    return data, audit, actions


def calibrate(validation):
    oos = [r for r in validation if r["split"] == "oos_val"]
    assert len(validation) == 3100 and len(oos) == 100
    return {s: sorted((r[s] for r in oos), reverse=True)[5] for s in ("score", "margin")}


def accepted(row, policy, thresholds):
    return policy == "always" or row[policy] > thresholds[policy]


def ratio(x, n):
    return round(x / n, 6) if n else None


def wilson(x, n):
    z = 1.959963984540054
    p = x / n
    den = 1 + z**2 / n
    center = (p + z**2 / (2*n)) / den
    half = z * math.sqrt((p*(1-p) + z**2/(4*n)) / n) / den
    return [round(max(0, center-half), 6), round(min(1, center+half), 6)]


def outcomes(rows, policy, thresholds):
    inside = [r for r in rows if r["gold"] >= 0]
    outside = [r for r in rows if r["gold"] < 0]
    correct = sum(accepted(r, policy, thresholds) and r["top"] == r["gold"] for r in inside)
    wrong = sum(accepted(r, policy, thresholds) and r["top"] != r["gold"] for r in inside)
    false = sum(accepted(r, policy, thresholds) for r in outside)
    a = correct + wrong + false
    n_i, n_o = len(inside), len(outside)
    return {"supported": n_i, "supported_right": correct, "supported_wrong": wrong,
            "supported_abstain": n_i - correct - wrong, "supported_coverage": ratio(correct + wrong, n_i),
            "unsupported": n_o, "unsupported_dispatched": false, "unsupported_abstain": n_o - false,
            "unsupported_false_acceptance": ratio(false, n_o),
            "unsupported_false_acceptance_wilson95": wilson(false, n_o) if n_o else None,
            "coverage": ratio(a, len(rows)), "accepted_error": ratio(wrong + false, a)}


def mix(m, p):
    n, o = m["supported"], m["unsupported"]
    wrong_i = m["supported_wrong"] / n
    accept_i = (m["supported_right"] + m["supported_wrong"]) / n
    accept_o = m["unsupported_dispatched"] / o
    coverage = (1-p)*accept_i + p*accept_o
    error = (1-p)*wrong_i + p*accept_o
    return {"coverage": round(coverage, 6), "error_per_request": round(error, 6),
            "error_per_dispatch": round(error / coverage, 6)}


def leaked(row):
    return any(row[k] for k in ("exact_train", "edit_train", "exact_val", "edit_val"))


def run(directory):
    rows, audit, actions = load(directory)
    validation = [r for r in rows if r["split"] in ("val", "oos_val")]
    thresholds = calibrate(validation)
    test = [r for r in rows if r["split"] in ("test", "oos_test")]
    evaluation = lambda group: {s: outcomes(group, s, thresholds) for s in POLICIES}
    main = evaluation(test)
    audit_groups = defaultdict(list)
    for r in test:
        if r["split"] == "oos_test" and r["index"] in audit:
            assessment = audit[r["index"]]["assessment"]
            audit_groups[assessment].append(r)
            if assessment != "other":
                audit_groups["adjacent_including_plausible"].append(r)
    paired = {}
    for group, subset in (("oos", [r for r in test if r["gold"] < 0]),
                          ("supported_right", [r for r in test if r["top"] == r["gold"]]),
                          ("supported_wrong", [r for r in test if r["gold"] >= 0 and r["top"] != r["gold"]])):
        counts = Counter()
        for r in subset:
            score, margin = (accepted(r, s, thresholds) for s in ("score", "margin"))
            status = ("both" if score and margin else "score_only" if score
                      else "margin_only" if margin else "neither")
            counts[status] += 1
        paired[group] = dict(counts)
    audit_summary = {}
    for k, subset in sorted(audit_groups.items()):
        audit_summary[k] = {"n": len(subset)}
        for s in POLICIES:
            decision = [r for r in subset if accepted(r, s, thresholds)]
            audit_summary[k][s] = {
                "accepted": len(decision),
                "accepted_to_annotated_neighbor": sum(
                    actions[r["top"]]["intent"] == audit[r["index"]]["neighbor"] for r in decision
                ),
            }
    diagnostics = {}
    for split in sorted({r["split"] for r in rows}):
        subset = [r for r in rows if r["split"] == split]
        counts = {k: sum(r[k] for r in subset) for k in (
            "exact_train", "edit_train", "conflict_train", "exact_val", "edit_val",
            "conflict_val", "name_in_text")}
        counts["any_exact_or_edit"] = sum(leaked(r) for r in subset)
        diagnostics[split] = counts
    return {
        "thresholds_strictly_greater": thresholds, "validation": evaluation(validation),
        "test": main, "test_without_earlier_exact_or_edit": evaluation([r for r in test if not leaked(r)]),
        "prevalence": {s: {str(p): mix(main[s], p) for p in (.01, .05, .10, .20, .50)} for s in POLICIES},
        "earlier_overlap_and_gold_name": diagnostics, "paired_test_dispatches": paired,
        "blind_oos_audit": audit_summary,
        "supported_test_by_gold_name": {
            k: evaluation([r for r in test if r["gold"] >= 0 and r["name_in_text"] == flag])
            for k, flag in (("literal_name_present", 1), ("literal_name_absent", 0))
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=HERE)
    parser.add_argument("--check", action="store_true", help="Require equality to the stored result.")
    args = parser.parse_args()
    summary = run(args.data_dir)
    if args.check:
        assert summary == json.loads((args.data_dir / "results.json").read_text()), "Results differ"
        print("Verified 8,600 score rows, validation cutoffs, blinded slice, and all reported metrics.")
    else:
        print(json.dumps(summary, sort_keys=True, indent=2))
