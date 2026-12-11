"""Estimate formulation sensitivity and compare with unrelated, length-matched histories."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from evaluate import build_pairs, digest, features, get_rows, key, norm, scores, write_json
from semantic import semantic_features


def formulation_checks(rows):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["normalized_question_sha256"]].append(r)
    dominant, main_rows = max(grouped.items(), key=lambda item: (len(item[1]), item[0]))
    methods = list(rows[0]["correct"])
    remainder = [r for r in rows if r["normalized_question_sha256"] != dominant]
    mean_diff = np.array([
        np.mean([r["correct"]["full"] - r["correct"]["title"] for r in grouped[k]])
        for k in sorted(grouped)
    ])
    rng = np.random.default_rng(932871)
    boot = rng.choice(mean_diff, size=(10000, len(mean_diff)), replace=True).mean(axis=1)
    return {
        "largest_form_cases": len(main_rows), "forms": len(grouped),
        "other_cases": len(remainder), "other_cases_correct": {
            m: sum(r["correct"][m] for r in remainder) for m in methods
        },
        "equal_form_full_minus_title": float(mean_diff.mean()),
        "equal_form_bootstrap_95": np.quantile(boot, [0.025, 0.975]).tolist(),
    }


def unrelated_donors(pairs):
    cases = [row for _, a, b in pairs for row in (a, b)]
    donors = {}
    for _, left, right in pairs:
        banned = {norm(left["History"][0]), norm(right["History"][0])}
        eligible = [c for c in cases if norm(c["History"][0]) not in banned]
        for r in (left, right):
            def order(c):
                distance = abs(r["Question_no"] - c["Question_no"])
                order_hash = digest(f"CANARD-unrelated-20261202|{key(r)}|{key(c)}")
                return distance, order_hash
            donors[key(r)] = min(eligible, key=order)
    return donors


def donor_checks(pairs, donors, cosine):
    cases = []
    for pair, a, b in pairs:
        options = sorted((a, b), key=lambda r: digest("CANARD-options-20261202|" + key(r)))
        for target, partner in ((a, b), (b, a)):
            donor = donors[key(target)]
            predictions = [scores(target, donor, c["Rewrite"], cosine) for c in options]
            assert key(target) != key(donor) and key(partner) != key(donor)
            gold = [key(opt) for opt in options].index(key(target))
            cases.append({
                "pair": pair, "target": key(target), "donor": key(donor),
                "turn_count_distance": abs(target["Question_no"] - donor["Question_no"]),
                "correct": {m: int(gold == int(predictions[1][m] - predictions[0][m] > 1e-12))
                            for m in ("off_user", "off_both")},
            })
    return cases


def main(cache, results):
    train, test = get_rows(cache)
    pairs, _ = build_pairs(test)
    dons = unrelated_donors(pairs)
    output = {}
    for model in ("lexical", "semantic"):
        path = results / ("cases.json" if model == "lexical" else "semantic-cases.json")
        rows = json.loads(path.read_text())
        sim = features(train, test, pairs)[0] if model == "lexical" else semantic_features(cache, pairs)
        unrelated = donor_checks(pairs, dons, sim)
        write_json(results / f"{model}-unrelated.json", unrelated)
        output[model] = {
            **formulation_checks(rows),
            "unrelated_donor_correct": {m: sum(r["correct"][m] for r in unrelated)
                                        for m in ("off_user", "off_both")},
            "unrelated_donor_unique": len({r["donor"] for r in unrelated}),
            "unrelated_equal_history_length": sum(r["turn_count_distance"] == 0 for r in unrelated),
        }
    write_json(results / "sensitivity.json", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    main(args.cache, args.results)
