"""Train the common scorer, choose a development threshold and produce one row per held-out trial."""
import argparse
import csv
import gzip
import json
from pathlib import Path

from models import AtomicScorer, choose_global, scoped
from prepare import HELD, HERE, stable_json
from score import report


def reconstruct(row, atoms, mode="official"):
    parts = [atoms[key]["text"] for key in row["atoms"]]
    if mode == "forward":
        return " and then ".join(parts)
    if mode == "reversed":
        return " and then ".join(reversed(parts))
    text = parts[0]
    for join, part in zip(row["joins"], parts[1:]):
        text += f" {join} {part}"
    return text


def select_threshold(dev, atoms, model):
    rankings = [(r["labels"], model.rank(reconstruct(r, atoms))) for r in dev]
    scores = {}
    for percent in range(10, 100, 5):
        correct = sum(set(choose_global(rank, percent / 100)) == set(gold) for gold, rank in rankings)
        scores[percent] = correct
    # For equal exact-set counts, choose the highest threshold to avoid unnecessary labels.
    best = max(scores, key=lambda percent: (scores[percent], percent))
    return best / 100, scores


def predict(model, threshold, text):
    ranking = model.rank(text)
    segments = scoped(text, model)
    return {
        "single": [ranking[0][0]],
        "top2": [item[0] for item in ranking[:2]],
        "global": choose_global(ranking, threshold),
        "scoped": [label for label, _ in segments],
    }, segments


def run(inputs, out):
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(inputs, "rt", encoding="utf-8") as handle:
        prepared = json.load(handle)
    atoms = prepared["atoms"]
    train = [(reconstruct(r, atoms), r["labels"][0]) for r in prepared["train"]]
    model = AtomicScorer(train)
    threshold, dev_grid = select_threshold(prepared["dev"], atoms, model)
    ledger = []
    for row in prepared["test"]:
        modes = ["official", "forward", "reversed"] if len(row["labels"]) > 1 else ["official"]
        for mode in modes:
            text = reconstruct(row, atoms, mode)
            pred, scopes = predict(model, threshold, text)
            labels = row["labels"] if mode != "reversed" else row["labels"][::-1]
            ledger.append({
                "id": mode + "/" + row["id"], "source_id": row["id"], "family": mode, "text": text,
                "reserved": any(set(pair) <= set(labels) for pair in HELD),
                "gold": labels, "predictions": pred, "scopes": scopes,
            })
    with (HERE / "controls.tsv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            expected = row["requested_label@target (| separated)"]
            instances = [] if expected == "-" else [x.split("@") for x in expected.split("|")]
            pred, scopes = predict(model, threshold, row["text"])
            ledger.append({
                "id": row["id"], "source_id": row["id"], "family": row["family"], "text": row["text"],
                "gold": [label for label, _ in instances], "targets": instances,
                "predictions": pred, "scopes": scopes,
            })
    stable_json(out / "predictions.json.gz", ledger, True)
    stable_json(out / "selection.json", {"global_fraction": threshold, "dev_rows": len(prepared["dev"]),
                                        "exact_by_percent_threshold": dev_grid})
    stable_json(out / "results.json", report(ledger))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--inputs", type=Path, default=HERE / "inputs.json.gz")
    args = parser.parse_args()
    run(args.inputs, args.out)
