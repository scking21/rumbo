"""Refit the fixed classifier and regenerate bounded score rows from the upstream corpus."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import urllib.request

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

HERE = Path(__file__).resolve().parent
REV = "828f8093932c8fe6ca7936c3d2e52903b1c523de"
URL = f"https://raw.githubusercontent.com/clinc/oos-eval/{REV}/data/"
FILES = {
    "data_full.json": "36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0",
    "domains.json": "b947b579d3b8e74b06f93b01083d8efaff2888b43a3e362533bd88a6e1211b3a",
}


def read_source(cache, name):
    path = cache / name
    if not path.exists():
        with urllib.request.urlopen(URL + name, timeout=60) as response:
            payload = response.read()
    else:
        payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != FILES[name]:
        raise ValueError(f"Source hash mismatch: {name}")
    if not path.exists():
        path.write_bytes(payload)
    return json.loads(payload)


def tokens(text):
    return tuple(re.findall(r"[^\W_]+", text.casefold()))


def deletions(words):
    return [words[:i] + words[i + 1:] for i in range(len(words))]


class EarlierRows:
    """Canonical equality and exhaustive one-token edit lookup in earlier split(s)."""

    def __init__(self, rows):
        self.exact = defaultdict(set)
        self.longer = set()
        self.replacements = defaultdict(set)
        for text, label in rows:
            words = tokens(text)
            self.exact[words].add(label)
            if len(words) >= 5:
                for i, shorter in enumerate(deletions(words)):
                    self.longer.add(shorter)
                    self.replacements[(i, shorter)].add(words[i])

    def check(self, words, label):
        matches = self.exact.get(words, set())
        near = False
        if len(words) >= 5:
            near = words in self.longer
            for i, shorter in enumerate(deletions(words)):
                neighbors = self.replacements.get((i, shorter), set())
                if (len(shorter) >= 5 and shorter in self.exact) or neighbors - {words[i]}:
                    near = True
                    break
        return int(bool(matches)), int(near), int(bool(matches - {label}))


def classify(train, action_id, splits):
    vectors = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5),
                                 min_df=2, sublinear_tf=True)),
    ])
    model = LinearSVC(C=1, tol=0.0001, max_iter=3000, dual=True, random_state=42)
    model.fit(vectors.fit_transform([text for text, _ in train]),
              [action_id[label] for _, label in train])
    result = {}
    for split, examples in splits.items():
        # This boundary is deliberately text-only. Labels are joined downstream.
        scores = model.decision_function(vectors.transform([text for text, _ in examples]))
        top_two = np.argsort(-scores, axis=1, kind="stable")[:, :2]
        result[split] = []
        for row, (first, second) in zip(scores, top_two):
            result[split].append((model.classes_[first], model.classes_[second],
                                  f"{row[first]:.7f}", f"{row[first] - row[second]:.7f}"))
    return result


def duplicate_stats(data):
    diagnostics = {}
    for split, rows in data.items():
        normalized = defaultdict(list)
        for text, label in rows:
            normalized[tokens(text)].append(label)
        diagnostics[split] = {
            "rows": len(rows),
            "normalized_unique_texts": len(normalized),
            "duplicate_rows_beyond_first": len(rows) - len(normalized),
            "conflicting_label_groups_within_split": sum(
                len(set(labels)) > 1 for labels in normalized.values()
            ),
        }
    return diagnostics


def rebuild(cache, out):
    cache.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    data = read_source(cache, "data_full.json")
    domains = read_source(cache, "domains.json")
    by_domain = {label: domain for domain, labels in domains.items() for label in labels}
    action_id = {label: i for i, label in enumerate(sorted(by_domain))}
    assert set(action_id) == {label for _, label in data["train"]} and len(action_id) == 150
    for split, n in {"train": 100, "val": 20, "test": 30}.items():
        assert Counter(label for _, label in data[split]) == {label: n for label in action_id}
    for split, n in {"oos_train": 100, "oos_val": 100, "oos_test": 1000}.items():
        assert Counter(label for _, label in data[split]) == {"oos": n}

    selected = {name: data[name] for name in ("val", "oos_val", "test", "oos_test")}
    predictions = classify(data["train"], action_id, selected)
    earlier_train = EarlierRows(data["train"] + data["oos_train"])
    earlier_val = EarlierRows(data["val"] + data["oos_val"])
    header = ["split", "index", "gold", "top", "runner", "score", "margin", "exact_train",
              "edit_train", "conflict_train", "exact_val", "edit_val", "conflict_val", "name_in_text"]
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(header)
    for split, rows in selected.items():
        for i, (text, label) in enumerate(rows):
            words = tokens(text)
            train_match = earlier_train.check(words, label)
            val_match = earlier_val.check(words, label) if "test" in split else (0, 0, 0)
            name_in_text = label != "oos" and f" {' '.join(tokens(label))} " in f" {' '.join(words)} "
            writer.writerow([split, i, action_id.get(label, -1), *predictions[split][i],
                             *train_match, *val_match, int(name_in_text)])
    # An empty header filename and zero mtime make the compressed bytes reproducible.
    with (out / "scores.tsv.gz").open("wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as z:
            z.write(buffer.getvalue().encode())
    with (out / "actions.tsv").open("w") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["id", "intent", "domain"])
        writer.writerows((i, label, by_domain[label]) for label, i in action_id.items())
    (out / "split-audit.json").write_text(json.dumps(duplicate_stats(data), indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=HERE)
    args = parser.parse_args()
    rebuild(args.cache, args.out)
