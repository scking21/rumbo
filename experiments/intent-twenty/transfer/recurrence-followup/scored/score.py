"""Score the frozen reader on public case objects using ordered answer equality."""

import argparse
import hashlib
import importlib.util
import json
import sys
from copy import deepcopy
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_SHA = "e5de8459efdd299397084cc51c7c38eb03a710bb0c55e70c42f0ea4dd0e659ac"
HOLDOUT_SHA = "07026f2d08cbb47c9d5fe404f71e3147250eb41af06ed73c22a6b9139b7da368"
READERS = {"flat": "legacy_baseline", "scoped": "baseline", "repair": "predict"}
PRIMARY = [("rec-01", "rec-02"), ("rec-03", "rec-04"), ("rec-05", "rec-06")]


def verified_digest(path, expected):
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError(f"{path.name}: expected {expected}, found {actual}")
    return actual


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def score(rows, model):
    result = []
    seen = set()
    for row in rows:
        case_id = row["id"]
        if case_id in seen:
            raise ValueError(f"duplicate case ID {case_id}")
        seen.add(case_id)
        public = {key: row["case"][key] for key in ("request", "window", "history")}
        predictions = {
            name: getattr(model, entry_point)(deepcopy(public))
            for name, entry_point in READERS.items()
        }
        result.append({
            "id": case_id,
            "case": public,
            "gold": row["gold"],
            "predictions": predictions,
            "exact": {name: pred == row["gold"] for name, pred in predictions.items()},
        })
    return result


def summarize(items, model_digest, holdout_digest):
    by_id = {item["id"]: item for item in items}
    totals = {}
    for name in READERS:
        totals[name] = {}
        for group in ("all", "list", "clarify"):
            selected = [row for row in items if group == "all" or row["gold"]["action"] == group]
            totals[name][group] = {
                "correct": sum(row["exact"][name] for row in selected),
                "denominator": len(selected),
                "returned_clarify": sum(row["predictions"][name]["action"] == "clarify" for row in selected),
            }
    comparisons = {}
    for earlier, later in combinations(READERS, 2):
        groups = {k: [] for k in ("gain", "loss", "both_correct", "both_wrong")}
        changed = []
        for row in items:
            was, now = row["exact"][earlier], row["exact"][later]
            group = {
                (False, True): "gain", (True, False): "loss",
                (True, True): "both_correct", (False, False): "both_wrong",
            }[was, now]
            groups[group].append(row["id"])
            if row["predictions"][earlier] != row["predictions"][later]:
                changed.append(row["id"])
        comparisons[f"{earlier}_to_{later}"] = {
            **groups, "any_output_change": changed,
            "net_correct": len(groups["gain"]) - len(groups["loss"]),
        }
    matched = []
    for first, second in PRIMARY:
        if first in by_id and second in by_id:
            left, right = by_id[first], by_id[second]
            matched.append({
                "case_ids": [first, second],
                "readers": {name: {
                    "both_exact": left["exact"][name] and right["exact"][name],
                    "correct_members": int(left["exact"][name]) + int(right["exact"][name]),
                    "distinct_outputs": left["predictions"][name] != right["predictions"][name],
                } for name in READERS},
            })
    return {
        "model_sha256": model_digest, "holdout_sha256": holdout_digest,
        "scoring_rule": "Exact answer object equality, including date order and multiplicity.",
        "reader_entry_points": READERS, "cases": len(items),
        "totals": totals, "paired_changes": comparisons, "primary_pairs": matched,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=ROOT / "model" / "predictor.py")
    parser.add_argument("--holdout", type=Path, default=ROOT / "sealed" / "holdout.json")
    parser.add_argument("--model-sha256", default=MODEL_SHA)
    parser.add_argument("--holdout-sha256", default=HOLDOUT_SHA)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    model_digest = verified_digest(args.model, args.model_sha256)
    holdout_digest = verified_digest(args.holdout, args.holdout_sha256)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("frozen_calendar_reader", args.model)
    model = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    items = score(json.loads(args.holdout.read_text(encoding="utf-8")), model)
    summary = summarize(items, model_digest, holdout_digest)
    args.out.mkdir(exist_ok=True, parents=True)
    write_json(args.out / "predictions.json", items)
    write_json(args.out / "summary.json", summary)


if __name__ == "__main__":
    main()
