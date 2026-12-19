"""Replay the study and keep keys from all predictors. Standard library only."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from model import from_text, project, resolve

ROOT = Path(__file__).resolve().parent
ARMS = ("status_board", "complete_checklist", "three_valued")
MODES = ("text", "annotated")


def load(name):
    return json.loads((ROOT / name).read_text())


def digest(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def run(split):
    cases = load(f"{split}.json")
    annotations = load(f"annotations/{split}.json")
    labels = load(f"keys/{split}.json")
    assert {c["id"] for c in cases} == set(annotations) == set(labels)
    rows = []
    for case in cases:
        case_id = case["id"]
        annotation = annotations[case_id]
        all_reports = [*case["common"], case["extra"]]
        assert len(all_reports) == len(annotation["reports"])
        for side, count in (("before", len(all_reports)-1), ("after", len(all_reports))):
            reports = all_reports[:count]
            observed_events = annotation["reports"][:count]
            estimates = {}
            for arm in ARMS:
                ans, policy, effects = from_text(case["instruction"], case["fields"], reports, arm)
                estimates["text/"+arm] = ans
                estimates["annotated/"+arm] = resolve(annotation["policy"], project(observed_events), arm)
            actual = labels[case_id][side]
            assert actual in ("ready", "blocked", "unresolved")
            rows.append({"id": case_id, "side": side, "expected": actual, "estimates": estimates,
                         "exact_policy_extraction": policy == annotation["policy"],
                         "exact_effect_sequence": effects == observed_events,
                         "equivalent_current_readings": project(effects) == project(observed_events)})
    summaries = {}
    for mode in MODES:
        for arm in ARMS:
            name = mode+"/"+arm
            wrong = [r for r in rows if r["estimates"][name] != r["expected"]]
            by_failure = Counter((r["expected"]+" -> "+r["estimates"][name]) for r in wrong)
            summaries[name] = {
                "exact": len(rows) - len(wrong), "n": len(rows),
                "correct_pairs": sum(all(r["estimates"][name] == r["expected"] for r in rows[i:i+2])
                                     for i in range(0, len(rows), 2)),
                "n_pairs": len(cases), "false_ready": sum(r["estimates"][name] == "ready" for r in wrong),
                "missed_ready": sum(r["expected"] == "ready" for r in wrong),
                "failure_counts": dict(sorted(by_failure.items())),
                "failures": [r["id"]+"/"+r["side"] for r in wrong]}
    contrasts = {}
    for mode in MODES:
        for other in ARMS[:2]:
            name = mode+"/"+other
            wins, losses = [], []
            for r in rows:
                base = r["estimates"][name] == r["expected"]
                cand = r["estimates"][mode+"/three_valued"] == r["expected"]
                if base != cand:
                    (wins if cand else losses).append(r["id"]+"/"+r["side"])
            contrasts[name] = {"gains": wins, "losses": losses}
    return {"summary": summaries, "paired_exact_contrasts": contrasts, "rows": rows,
            "policy_correct_scenarios": sum(r["exact_policy_extraction"] for r in rows[::2]),
            "effect_sequence_correct": sum(r["exact_effect_sequence"] for r in rows),
            "equivalent_current_readings": sum(r["equivalent_current_readings"] for r in rows),
            "gold_decision_counts": dict(Counter(r["expected"] for r in rows)),
            "changed_pairs": sum(rows[i]["expected"] != rows[i+1]["expected"] for i in range(0, len(rows), 2))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["development", "challenge", "both"], default="both")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    split_names = ("development", "challenge") if args.split == "both" else (args.split,)
    files = ["model.py", "PROTOCOL.md", "evaluate.py"]
    for name in split_names:
        files.extend([name+".json", f"annotations/{name}.json", f"keys/{name}.json"])
    result = {"hashes": {f: digest(f) for f in files}, "splits": {s: run(s) for s in split_names}}
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    for s, r in result["splits"].items():
        print(s, {k: f"{v['exact']}/{v['n']}" for k, v in r["summary"].items()})


if __name__ == "__main__":
    main()
