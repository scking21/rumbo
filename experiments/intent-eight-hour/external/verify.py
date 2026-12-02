"""Check selected reported metrics from original TSVs using independent arithmetic."""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


def check(cache, results):
    labeled = (cache / "test_with_labels.tsv").read_bytes()
    digest = hashlib.sha1(f"blob {len(labeled)}\0".encode() + labeled).hexdigest()
    assert digest == "9492ea784f2dfae26ee3c81cb501446097883dc9"
    gold = {}
    for row in csv.DictReader(labeled.decode("utf-8-sig").splitlines(), delimiter="\t"):
        topic, label = int(row["topic_id"]), int(row["clarification_need"])
        assert topic not in gold or gold[topic] == label
        gold[topic] = label
    rows = json.loads((results / "predictions.json").read_text())
    reported = json.loads((results / "scores.json").read_text())
    assert {r["topic_id"] for r in rows} == set(gold)
    support = Counter(gold.values())
    assert {str(k): v for k, v in support.items()} == reported["support_test"]
    reader_file = results / "reader.json"
    readers = {r["topic_id"]: r for r in json.loads(reader_file.read_text())} if reader_file.exists() else {}
    for model, scores in reported["scores"]["all"].items():
        err_sum, abs_sum, exact = 0, 0, 0
        matrix = [[0] * 4 for _ in range(4)]
        asks = {key: 0 for key in ["asks", "false_asks", "missed_high_need"]}
        for row in rows:
            topic = row["topic_id"]
            actual = gold[topic]
            if model == "reader":
                p = [v / 100 for v in readers[topic]["pct"]]
                pred = readers[topic]["score"]
            else:
                p = row["probabilities"][model]
                pred = max(range(1, 5), key=lambda label: p[label - 1])
            assert abs(sum(p) - 1) < 1e-8 and all(v >= 0 for v in p)
            err_sum += sum((sum(p[:k]) - int(actual <= k)) ** 2 for k in (1, 2, 3)) / 3
            abs_sum += abs(actual - pred)
            exact += pred == actual
            matrix[actual - 1][pred - 1] += 1
            ask = sum(p[2:]) >= 0.5
            asks["asks"] += ask
            asks["false_asks"] += ask and actual < 3
            asks["missed_high_need"] += not ask and actual >= 3
        assert math.isclose(err_sum / len(rows), scores["rps"], abs_tol=1e-10)
        assert math.isclose(abs_sum / len(rows), scores["mae"], abs_tol=1e-10)
        assert exact == scores["exact"] and scores["confusion_rows_gold_columns_forecast"] == matrix
        assert all(v == scores["actions"]["3"][k] for k, v in asks.items())
        weighted_f1 = 0
        for i in range(4):
            recall_denominator = sum(matrix[i])
            precision_denominator = sum(row[i] for row in matrix)
            denominator = recall_denominator + precision_denominator
            weighted_f1 += 2 * matrix[i][i] / denominator * recall_denominator if denominator else 0
        assert math.isclose(weighted_f1 / len(rows), scores["weighted_f1"], abs_tol=1e-10)
    print(f"Independent ordinal, weighted F1 and high-need arithmetic verified for {len(rows)} topics.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    check(args.cache, args.results)
