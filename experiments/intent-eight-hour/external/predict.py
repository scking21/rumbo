"""Fit the registered text predictors and freeze predictions without reading test gold."""

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import onnxruntime as ort
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from tokenizers import Tokenizer

from sources import get_splits, input_file, sha, words, write_json


def sentence_vectors(cache, requests):
    tokenizer = Tokenizer.from_file(str(input_file(cache, "tokenizer.json")))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(input_file(cache, "model.onnx")), options, providers=["CPUExecutionProvider"]
    )
    vectors = []
    for index in range(0, len(requests), 24):
        encoded = tokenizer.encode_batch(requests[index:index + 24])
        inputs = {
            "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
            "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
        }
        hidden = session.run(["last_hidden_state"], inputs)[0].astype(np.float64)
        mask = inputs["attention_mask"][:, :, None]
        pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
        vectors.extend(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
    return np.array(vectors)


def features(train, target, train_vectors, target_vectors):
    train_blocks, target_blocks = [], []
    for analyzer, bounds in [("word", (1, 2)), ("char_wb", (3, 5))]:
        v = TfidfVectorizer(analyzer=analyzer, ngram_range=bounds, min_df=2, sublinear_tf=True)
        train_blocks.append(v.fit_transform(train))
        target_blocks.append(v.transform(target))
    train_lex = sparse.hstack(train_blocks, format="csr")
    target_lex = sparse.hstack(target_blocks, format="csr")
    return {
        "lexical": (train_lex, target_lex),
        "semantic": (train_vectors, target_vectors),
        "combined": (
            sparse.hstack([train_lex, train_vectors], format="csr"),
            sparse.hstack([target_lex, target_vectors], format="csr"),
        ),
    }


def train_predict(matrices, labels, strength):
    model = LogisticRegression(C=strength, max_iter=2000, tol=1e-8, solver="lbfgs")
    model.fit(matrices[0], labels)
    if list(model.classes_) != [1, 2, 3, 4]:
        raise ValueError("Missing training classes")
    return model.predict_proba(matrices[1])


def ranked_probability_score(probabilities, labels):
    forecast = probabilities.cumsum(axis=1)[:, :3]
    truth = np.asarray(labels)[:, None] <= np.array([1, 2, 3])[None, :]
    return np.mean((forecast - truth) ** 2, axis=1)


def main(cache, out):
    train, dev, test, overlaps = get_splits(cache)
    requests = [t["request"] for t in train + dev + test]
    train_end = len(train)
    dev_end = train_end + len(dev)
    out.mkdir(parents=True, exist_ok=True)
    vectors = sentence_vectors(cache, requests)
    y_train = [t["label"] for t in train]
    y_dev = [t["label"] for t in dev]
    grid = (0.1, 1.0, 10.0, 100.0)
    dev_features = features(requests[:train_end], requests[train_end:dev_end],
                            vectors[:train_end], vectors[train_end:dev_end])
    final_features = features(requests[:dev_end], requests[dev_end:], vectors[:dev_end], vectors[dev_end:])
    counts = np.bincount(y_train + y_dev, minlength=5)[1:] + 1
    predictions = {"prevalence": np.tile(counts / counts.sum(), (len(test), 1))}
    tuning = {}
    for name, matrices in dev_features.items():
        scores = []
        for strength in grid:
            probs = train_predict(matrices, y_train, strength)
            scores.append(float(ranked_probability_score(probs, y_dev).mean()))
        best = min(c for c, score in zip(grid, scores) if score <= min(scores) + 1e-12)
        tuning[name] = {"grid": list(grid), "dev_rps": scores, "selected_C": best}
        predictions[name] = train_predict(final_features[name], y_train + y_dev, best)

    openers = {tuple(words(r)[:2]) for r in requests[:dev_end]}
    rows = []
    for index, topic in enumerate(test):
        rows.append({
            "topic_id": topic["id"],
            "unseen_opener": tuple(words(topic["request"])[:2]) not in openers,
            "probabilities": {name: np.round(probs[index], 10).tolist() for name, probs in predictions.items()},
        })
    write_json(out / "predictions.json", rows)
    write_json(out / "fit.json", {
        "overlaps_removed": overlaps,
        "support_train": dict(sorted(Counter(y_train).items())),
        "support_dev": dict(sorted(Counter(y_dev).items())),
        "tuning": tuning,
        "test_topics": len(test),
        "predictions_sha256": sha(out / "predictions.json"),
        "input_sha256": {name: sha(input_file(cache, name)) for name in
                         ("train.tsv", "dev.tsv", "test.tsv", "model.onnx", "tokenizer.json")},
    })
    print("Frozen predictions", sha(out / "predictions.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.cache, args.out)
