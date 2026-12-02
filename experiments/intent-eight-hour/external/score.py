"""Score previously frozen topic probabilities against the official test annotations."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.metrics import confusion_matrix, f1_score

from sources import get_splits, input_file, sha, test_labels, write_json


def rps(probs, gold):
    forecast = probs.cumsum(axis=1)[:, :3]
    return ((forecast - (gold[:, None] <= [1, 2, 3])) ** 2).mean(axis=1)


def actions(gold, asks, threshold):
    high = gold >= threshold
    return {
        "asks": int(asks.sum()),
        "false_asks": int((asks & ~high).sum()),
        "missed_high_need": int((~asks & high).sum()),
        "high_need": int(high.sum()),
        "low_need": int((~high).sum()),
    }


def scores(gold, probs, classes=None):
    if classes is None:
        classes = 1 + probs.argmax(axis=1)
    return {
        "n": int(len(gold)),
        "rps": float(rps(probs, gold).mean()),
        "exact": int((classes == gold).sum()),
        "mae": float(np.abs(classes - gold).mean()),
        "weighted_f1": float(f1_score(gold, classes, average="weighted", zero_division=0)),
        "confusion_rows_gold_columns_forecast": confusion_matrix(gold, classes, labels=[1, 2, 3, 4]).tolist(),
        "actions": {str(t): actions(gold, probs[:, t - 1:].sum(axis=1) >= 0.5, t) for t in (3, 4)},
    }


def contrast(values, mask):
    diff = values[mask]
    if not len(diff):
        return {"n": 0}
    rng = np.random.default_rng(274901)
    draws = rng.integers(0, len(diff), size=(10000, len(diff)))
    return {
        "n": len(diff), "mean": float(diff.mean()),
        "paired_bootstrap_95": np.quantile(diff[draws].mean(axis=1), [0.025, 0.975]).tolist(),
    }


def main(cache, forecasts, reader, out):
    fit = json.loads((forecasts.parent / "fit.json").read_text())
    if sha(forecasts) != fit["predictions_sha256"]:
        raise ValueError("Frozen supervised predictions do not match fit manifest")
    rows = json.loads(forecasts.read_text())
    _, _, test, _ = get_splits(cache)
    official, variants = test_labels(cache, test)
    if {r["topic_id"] for r in rows} != {t["id"] for t in test} or len(rows) != len(test):
        raise ValueError("Forecast coverage mismatch")
    gold = np.array([official[r["topic_id"]] for r in rows])
    probs = {name: np.array([r["probabilities"][name] for r in rows]) for name in rows[0]["probabilities"]}
    classes = {}
    if reader:
        reader_rows = json.loads(reader.read_text())
        mapped = {r["topic_id"]: r for r in reader_rows}
        if len(reader_rows) != len(mapped) or set(mapped) != {r["topic_id"] for r in rows}:
            raise ValueError("Incomplete reader forecasts")
        classes["reader"] = np.array([mapped[r["topic_id"]]["score"] for r in rows])
        probs["reader"] = np.array([mapped[r["topic_id"]]["pct"] for r in rows]) / 100
    for matrix in probs.values():
        if not (np.all(np.isfinite(matrix)) and np.all(matrix >= 0) and np.allclose(matrix.sum(axis=1), 1)):
            raise ValueError("Invalid forecast distribution")
    unseen = np.array([r["unseen_opener"] for r in rows])
    groups = {"all": np.ones(len(rows), dtype=bool), "seen_openers": ~unseen, "unseen_openers": unseen}
    summaries = {}
    for name, group in groups.items():
        summaries[name] = {model: scores(gold[group], p[group], classes[model][group] if model in classes else None)
                           for model, p in probs.items()} if group.any() else {}
    diff = rps(probs["combined"], gold) - rps(probs["lexical"], gold)
    result = {
        "repeated_labeled_wordings": variants,
        "support_test": dict(sorted(Counter(gold.tolist()).items())),
        "input_test_gold_sha256": sha(input_file(cache, "test_with_labels.tsv")),
        "forecasts_sha256": sha(forecasts),
        "reader_sha256": sha(reader) if reader else None,
        "scores": summaries,
        "combined_minus_lexical": {name: contrast(diff, group) for name, group in groups.items()},
        "fixed_policies": {str(t): {
            "always_ask": actions(gold, np.ones(len(gold), dtype=bool), t),
            "never_ask": actions(gold, np.zeros(len(gold), dtype=bool), t),
        } for t in (3, 4)},
    }
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "scores.json", result)
    print("Test results", sha(out / "scores.json"), "on", len(gold), "topics")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--reader", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.cache, args.forecasts, args.reader, args.out)
