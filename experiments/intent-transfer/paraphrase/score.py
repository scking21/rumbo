"""Replay development threshold selection and held-out PAWS metrics without any dependencies."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = ("bag", "order", "role")
POLICIES = ("cap_1pct", "cap_5pct", "balanced")


def read_scores(path):
    splits = {"dev": [], "test": []}
    ids = set()
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            split = row.pop("split")
            row = {k: int(v) for k, v in row.items()}
            key = (split, row["id"])
            if key in ids or row["label"] not in (0, 1) or row["same_bag"] not in (0, 1):
                raise ValueError(f"Invalid scored row: {key}")
            if any(not 0 <= row[m] <= 1_000_000 for m in MODELS):
                raise ValueError(f"Invalid score: {key}")
            ids.add(key)
            splits[split].append(row)
    return splits


def select(rows, model):
    positives = sum(row["label"] for row in rows)
    negatives = len(rows) - positives
    tp = fp = 0
    choices = [(1_000_001, tp, fp)]
    ordered = sorted(rows, key=lambda r: -r[model])
    for score, group in itertools.groupby(ordered, key=lambda r: r[model]):
        labels = [r["label"] for r in group]
        tp += sum(labels)
        fp += len(labels) - sum(labels)
        choices.append((score, tp, fp))
    limits = {}
    for cap in (1, 5):
        allowed = [c for c in choices if 100*c[2] <= cap*negatives]
        limits[f"cap_{cap}pct"] = max(allowed, key=lambda c: (c[1], -c[2], c[0]))[0]
    # Exact integer ranking of balanced accuracy. The additive constant cancels.
    limits["balanced"] = max(choices, key=lambda c: (c[1]*negatives - c[2]*positives,
                                                      -c[2], c[0]))[0]
    return limits


def fraction(part, total):
    return round(part / total, 6) if total else None


def measure(rows, model, threshold):
    counts = Counter((row["label"], int(row[model] >= threshold)) for row in rows)
    tn, fp, fn, tp = (counts[k] for k in ((0,0), (0,1), (1,0), (1,1)))
    return dict(tn=tn, fp=fp, fn=fn, tp=tp, merged=tp+fp, false_merge_rate=fraction(fp,tn+fp),
                lost_paraphrase_rate=fraction(fn,tp+fn), merge_precision=fraction(tp,tp+fp))


def evaluate(path):
    splits = read_scores(path)
    thresholds = {m: select(splits["dev"], m) for m in MODELS}
    metrics = {}
    for m in MODELS:
        metrics[m] = {}
        for policy, threshold in thresholds[m].items():
            metrics[m][policy] = {
                "threshold": threshold,
                "dev": measure(splits["dev"], m, threshold),
                "test": measure(splits["test"], m, threshold),
                "test_same_bag": measure((r for r in splits["test"] if r["same_bag"]),
                                         m, threshold)}
    # Use paired outcomes from each model's 5% development operating point.
    paired = Counter()
    for r in splits["test"]:
        order_merges = int(r["order"] >= thresholds["order"]["cap_5pct"])
        role_merges = int(r["role"] >= thresholds["role"]["cap_5pct"])
        paired[(r["label"], order_merges, role_merges)] += 1
    pairing = [{"label": l, "order_merge": o, "role_merge": r, "n": paired[l,o,r]}
               for l,o,r in itertools.product((0,1), repeat=3)]
    return {"scores_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "rows": {s:len(rows) for s, rows in splits.items()},
            "operating_points": metrics, "test_primary_paired": pairing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, default=ROOT / "scores.tsv.gz")
    parser.add_argument("--verify", type=Path,
                        help="Compare recalculated output to this saved report")
    args = parser.parse_args()
    result = evaluate(args.scores)
    if args.verify:
        if result != json.loads(args.verify.read_text()):
            raise SystemExit("Replay differs from recorded results")
        print("Reproduced development thresholds, test counts, same-bag slices and paired decisions.")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
