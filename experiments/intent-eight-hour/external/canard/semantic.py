"""Repeat the registered source comparisons using pinned frozen sentence embeddings."""

import argparse
import sys
from pathlib import Path

from evaluate import build_pairs, get_rows, norm, run_pairs, summary, write_json

# Reuse the same pinned encoder and masking implementation as the companion study.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from predict import sentence_vectors


def semantic_features(cache, pairs):
    source = set()
    for _, left, right in pairs:
        for row in (left, right):
            source.update(row["History"])
            source.update((norm(row["Question"]), row["Rewrite"]))
    strings = sorted(source)
    vectors = sentence_vectors(cache, strings)
    mapping = {s: v for s, v in zip(strings, vectors)}

    def cosine(left, right):
        return float(mapping[left] @ mapping[right])

    return cosine


def main(cache, out):
    _, test = get_rows(cache)
    pairs, counts = build_pairs(test)
    rows = run_pairs(pairs, semantic_features(cache, pairs))
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "semantic-cases.json", rows)
    write_json(out / "semantic-summary.json", summary(rows, counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.cache, args.out)
