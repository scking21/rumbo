"""Reproduce with Python 3.10+. Run without arguments to check the stored results."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
from readers import ROLES, UNKNOWN, action_roles, nearest_owner, whole_task

ROOT = Path(__file__).resolve().parent
READERS = {
    "whole_task": whole_task,
    "nearest_person": nearest_owner,
    "action_roles": action_roles,
}


def verify_checksums(manifest):
    for line in (ROOT / manifest).read_text().splitlines():
        expected, source = line.split()
        actual = sha256((ROOT / source).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Frozen input changed: {source}")


def classify(guess, target):
    if guess == target:
        return "correct"
    if guess == UNKNOWN:
        return "withheld"
    if target == UNKNOWN:
        return "invented"
    return "wrong"


def score(rows, arm):
    totals = Counter()
    matrix = defaultdict(Counter)
    pairs = defaultdict(list)
    by_family = defaultdict(Counter)
    by_contrast = defaultdict(Counter)
    for row in rows:
        pred, key = row[arm], row["reference"]
        exact = pred == key
        pairs[row["pair"]].append(exact)
        for counts in (by_family[row["family"]], by_contrast[row["contrast"]]):
            counts.update({"cards": 1, "exact": int(exact)})
        totals.update({"cards": 1, "exact_cards": int(exact)})
        for role, target in key.items():
            guess = pred[role]
            outcome = classify(guess, target)
            matrix[role][outcome] += 1
            totals[outcome] += 1
            if target == UNKNOWN:
                totals["undetermined_slots"] += 1
            else:
                totals["determinate_slots"] += 1
            if guess == "assistant" and guess != target:
                totals["unsupported_assistant"] += 1
                matrix[role]["unsupported_assistant"] += 1
            if guess not in {UNKNOWN, "none"} and guess != target:
                totals["wrong_named_holder"] += 1
            if target not in {UNKNOWN, "none"} and guess == UNKNOWN:
                totals["withheld_named_holder"] += 1
    if any(len(bits) != 2 for bits in pairs.values()):
        raise ValueError("Expected two cards per pair")
    totals["pairs"] = len(pairs)
    totals["exact_pairs"] = sum(all(bits) for bits in pairs.values())
    return {
        "totals": totals,
        "by_role": matrix,
        "by_family": by_family,
        "by_contrast": by_contrast,
    }


def evaluate():
    verify_checksums("pre-holdout.sha256")
    cards = [json.loads(line) for line in (ROOT / "cards.jsonl").read_text().splitlines()]
    # Produce all predictions from the visible message before opening scoring metadata.
    predictions = {
        card["id"]: {name: reader(card["message"]) for name, reader in READERS.items()}
        for card in cards
    }
    verify_checksums("pre-score.sha256")
    reference = json.loads((ROOT / "reference.json").read_text())
    if len(cards) != len(predictions) or predictions.keys() != reference.keys():
        raise ValueError("Card IDs must be unique and agree with the reference")
    rows = []
    for card in cards:
        key = reference[card["id"]]
        if set(key["owners"]) != set(ROLES):
            raise ValueError("Every key must include each role")
        rows.append({
            **card,
            "family": key["family"],
            "pair": key["pair"],
            "contrast": key["contrast"],
            "reference": key["owners"],
            **predictions[card["id"]],
        })
    original_totals = {name: score(rows, name)["totals"] for name in READERS}
    amendments = json.loads((ROOT / "reference-amendments.json").read_text())
    audit = json.loads((ROOT / "blind-audit.json").read_text())["answers"]
    checked = []
    for row in rows:
        if row["id"] in audit:
            expected = [row["reference"][r] for r in ROLES]
            checked.append([given == target for given, target in zip(audit[row["id"]], expected, strict=True)])
        if row["id"] in amendments:
            fix = amendments[row["id"]]
            if row["reference"][fix["role"]] != fix["original"]:
                raise ValueError("Amendment does not match the frozen reference")
            row["reference"] = {**row["reference"], fix["role"]: fix["corrected"]}
    if not amendments.keys() <= predictions.keys() or len(checked) != len(audit):
        raise ValueError("Audit or amendment includes a missing card")
    audit_score = {
        "cards": len(checked), "exact_cards": sum(all(bits) for bits in checked),
        "slots": sum(map(len, checked)), "correct_slots": sum(map(sum, checked)),
    }
    arms = {name: score(rows, name) for name in READERS}
    comparison = {}
    for baseline in ("whole_task", "nearest_person"):
        table = Counter()
        for row in rows:
            wins = (
                row["action_roles"] == row["reference"],
                row[baseline] == row["reference"],
            )
            category = {
                (True, True): "both_exact", (False, False): "neither_exact",
                (True, False): "candidate_only", (False, True): "baseline_only",
            }[wins]
            table[category] += 1
        comparison[baseline] = table
    return {
        "arms": arms, "paired_card_comparison": comparison, "cards": rows,
        "original_key_totals": original_totals, "blind_reference_check": audit_score,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="save reproduced measurements")
    args = parser.parse_args()
    results = evaluate()
    payload = json.dumps(results, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    target = ROOT / "results.json"
    if args.write:
        target.write_text(payload)
    elif target.read_text() != payload:
        raise SystemExit("Stored results differ from this run.")
    print(json.dumps({name: arm["totals"] for name, arm in results["arms"].items()}, indent=2))


if __name__ == "__main__":
    main()
