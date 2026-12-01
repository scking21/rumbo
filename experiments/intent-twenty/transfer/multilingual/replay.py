"""Verify the freeze and six first returns, score the registered lexical models, and replay metrics."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import platform

import numpy as np
import scipy
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from prepare import CATALOG, LOCALES, ROOT, digest, freeze, source_rows


def verify_hashfile(path):
    for line in path.read_text().splitlines():
        expected, relative_path = line.split("  ", maxsplit=1)
        if digest(ROOT / relative_path) != expected:
            raise ValueError(f"checksum mismatch in {relative_path}")


def read_packets():
    items = {}
    by_packet = {}
    for packet in sorted((ROOT / "packets").glob("*.json")):
        rows = json.loads(packet.read_text())["items"]
        by_packet[packet.stem] = {r["id"] for r in rows}
        assert len(by_packet[packet.stem]) == 12
        for row in rows:
            assert row["id"] not in items
            items[row["id"]] = {"locale": packet.stem.rsplit("-", 1)[0], "utterance": row["utterance"]}
    assert len(items) == 72 and len(by_packet) == 6
    return items, by_packet


def read_native(by_packet):
    verify_hashfile(ROOT / "RETURNS.sha256")
    results = {}
    for packet, required in by_packet.items():
        raw = json.loads((ROOT / f"returns/{packet}.json").read_text())
        assert isinstance(raw, list)
        if not all(isinstance(r, dict) and set(r) == {"id", "intent"} and isinstance(r["intent"], str) for r in raw):
            raise ValueError(f"invalid answer structure in {packet}")
        if len(raw) != len(required) or {r["id"] for r in raw} != required:
            raise ValueError(f"missing, repeated or unexpected ids in {packet}")
        results.update({r["id"]: r["intent"] for r in raw})
    return results


def train_centroids(locale):
    corpus = [r for r in source_rows(locale) if r["partition"] == "train" and r["intent"] in CATALOG]
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, strip_accents=None,
                                 norm="l2", use_idf=True, smooth_idf=True, sublinear_tf=False, min_df=1)
    training_vectors = vectorizer.fit_transform([r["utt"] for r in corpus])
    intents = np.array([r["intent"] for r in corpus])
    centroids = normalize(np.stack([
        np.asarray(training_vectors[intents == label].mean(axis=0)).ravel() for label in CATALOG
    ]))
    training_stats = {
        "rows": int(training_vectors.shape[0]), "vocabulary_size": int(training_vectors.shape[1]),
        "per_intent": {k: int(np.sum(intents == k)) for k in CATALOG}
    }
    return vectorizer, centroids, training_stats


def classify(model, items):
    vec, centroids, _stats = model
    ids = list(items)
    transformed = vec.transform([items[i]["utterance"] for i in ids])
    positions = np.asarray(transformed @ centroids.T).argmax(axis=1)
    labels = list(CATALOG)
    return {i: labels[position] for i, position in zip(ids, positions, strict=True)}


def pair_stats(source, first, second):
    result = Counter()
    for cases in source.values():
        a, b = cases[first], cases[second]
        outcome = ("right" if a["correct"] else "wrong") + "_" + ("right" if b["correct"] else "wrong")
        result[outcome] += 1
        result["identical_predictions"] += a["predicted"] == b["predicted"]
    return {k: result[k] for k in ("right_right", "right_wrong", "wrong_right", "wrong_wrong", "identical_predictions")}


def summarize(gold, items, predictions):
    scored = []
    sources = defaultdict(dict)
    for g in gold:
        i = g["id"]
        assert items[i]["locale"] == g["locale"]
        p = predictions[i]
        row = {
            "id": i, "source_id": g["source_id"], "packet": g["packet"], "locale": g["locale"],
            "utterance": items[i]["utterance"], "gold": g["intent"], "predicted": p, "correct": g["intent"] == p
        }
        scored.append(row)
        sources[g["source_id"]][g["locale"]] = row
    assert set(predictions) == {g["id"] for g in gold}
    assert len(sources) == 24 and all(set(v) == set(LOCALES) for v in sources.values())

    locale_stats = {}
    for locale in LOCALES:
        target = [r for r in scored if r["locale"] == locale]
        correct = sum(r["correct"] for r in target)
        scores = {intent: sum(r["correct"] for r in target if r["gold"] == intent) for intent in CATALOG}
        assert all(sum(r["gold"] == k for r in target) == 3 for k in CATALOG)
        locale_stats[locale] = {"correct": correct, "denominator": len(target), "accuracy": correct / len(target),
                                "correct_per_intent_out_of_three": scores}

    return {
        "locale": locale_stats,
        "sources_correct_all_three": sum(all(r["correct"] for r in s.values()) for s in sources.values()),
        "sources_same_prediction_all_three": sum(len({r["predicted"] for r in s.values()}) == 1 for s in sources.values()),
        "source_denominator": len(sources),
        "pairwise": {f"{a}_then_{b}": pair_stats(sources, a, b) for j, a in enumerate(LOCALES) for b in LOCALES[j+1:]},
        "out_of_catalog_count": sum(r["predicted"] not in CATALOG for r in scored),
        "errors": [r for r in scored if not r["correct"]]
    }, scored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Verify freezes and return shapes without scoring")
    args = parser.parse_args()
    verify_hashfile(ROOT / "FROZEN.sha256")
    items, by_packet = read_packets()
    native = read_native(by_packet)
    if args.verify_only:
        print("Verified 6 frozen packets, 6 first returns, and 72 unique answers.")
        return
    manifest = json.loads((ROOT / "selection_manifest.json").read_text())
    gold = manifest["gold"]
    for relative, expected in manifest["license_and_source_sha256"].items():
        if digest(ROOT / relative) != expected:
            raise ValueError(f"changed dataset input {relative}")
    output_dir = ROOT / "output"
    output_dir.mkdir(exist_ok=True)
    models = {locale: train_centroids(locale) for locale in LOCALES}
    english = classify(models["en-US"], items)
    matched = {}
    for locale in LOCALES:
        subset = {i: r for i, r in items.items() if r["locale"] == locale}
        matched.update(classify(models[locale], subset))
        if locale == "en-US":
            assert all(english[i] == matched[i] for i in subset)
    summary = {"freeze_sha256": digest(ROOT / "FROZEN.sha256"),
               "returns_manifest_sha256": digest(ROOT / "RETURNS.sha256"),
               "runtime": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                           "numpy": np.__version__, "scipy": scipy.__version__},
               "training_stats_by_locale": {l: m[2] for l, m in models.items()}, "systems": {}}
    for name, predictions in (("model_first_returns", native), ("english_train_lexical", english),
                              ("locale_matched_train_lexical", matched)):
        report, rows = summarize(gold, items, predictions)
        summary["systems"][name] = report
        freeze(output_dir / f"{name}_scored.json", rows)
    freeze(output_dir / "summary.json", summary)
    print(json.dumps({k: {"correct_by_locale": {l: v["correct"] for l, v in s["locale"].items()},
                             "all_three_correct": s["sources_correct_all_three"]}
                      for k, s in summary["systems"].items()}, indent=2))


if __name__ == "__main__":
    main()
