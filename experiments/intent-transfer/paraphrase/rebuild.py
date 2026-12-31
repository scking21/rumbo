"""Fit and score from the checksum-pinned original English PAWS-Wiki archive."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import urllib.error
import urllib.request

# Fix the thread count for reproducible tiny histogram trees.
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from features import features

NAME = "paws_wiki_labeled_final.tar.gz"
EXPECTED = "1aad6cbb8a90b15563a0c154752c2b2c8e3bc5bdaa125172214d598bc76bc9fd"
UPSTREAM = "https://storage.googleapis.com/paws/english/" + NAME
CAPTURE = "https://web.archive.org/web/20250731054122id_/" + UPSTREAM
SIZES = {"train": 49401, "dev": 8000, "test": 8000}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive_path(scratch):
    path = scratch / NAME
    if not path.exists():
        for url in (UPSTREAM, CAPTURE):
            try:
                with urllib.request.urlopen(url, timeout=90) as response:
                    data = response.read()
            except (urllib.error.URLError, TimeoutError):
                if url == CAPTURE:
                    raise
                continue
            if digest(data) != EXPECTED:
                raise ValueError(f"Downloaded content does not match original PAWS archive: {url}")
            path.write_bytes(data)
            break
    if digest(path.read_bytes()) != EXPECTED:
        raise ValueError(f"Original archive checksum mismatch: {path}")
    return path


def load_splits(path):
    splits, audit = {}, {}
    previous_sentences, previous_pairs = set(), set()
    with tarfile.open(path, "r:gz") as tar:
        for split, n in SIZES.items():
            data = tar.extractfile(f"final/{split}.tsv").read()
            reader = csv.DictReader(io.StringIO(data.decode("utf-8")),
                                    delimiter="\t", quoting=csv.QUOTE_NONE)
            groups, ids = defaultdict(list), set()
            for row in reader:
                sentence1, sentence2 = row["sentence1"], row["sentence2"]
                key = tuple(sorted(" ".join(s.casefold().split()) for s in (sentence1, sentence2)))
                idx, label = int(row["id"]), int(row["label"])
                if idx in ids or label not in (0, 1) or None in row:
                    raise ValueError(f"Malformed PAWS row: {split}/{idx}")
                ids.add(idx)
                groups[key].append((idx, sentence1, sentence2, label))
            if len(ids) != n:
                raise ValueError(f"Wrong size for {split}")
            kept = []
            conflict_rows = dupe_rows = cross_rows = duplicate_groups = 0
            for pair, group in groups.items():
                if len(group) > 1:
                    duplicate_groups += 1
                if len({row[3] for row in group}) > 1:
                    conflict_rows += len(group)
                    continue
                dupe_rows += len(group)-1
                if any(s in previous_sentences for s in pair):
                    cross_rows += 1
                    continue
                kept.append(min(group))
            sentences = {s for pair in groups for s in pair}
            audit[split] = dict(official=n, eligible=len(kept), unique_pairs=len(groups),
                                unique_sentences=len(sentences), duplicate_groups=duplicate_groups,
                                dropped_same_label_duplicates=dupe_rows,
                                dropped_conflicting_rows=conflict_rows,
                                overlapping_earlier_pairs=len(set(groups) & previous_pairs),
                                overlapping_earlier_sentences=len(sentences & previous_sentences),
                                dropped_for_earlier_sentence=cross_rows, tsv_sha256=digest(data))
            splits[split] = sorted(kept)
            previous_sentences.update(sentences)
            previous_pairs.update(groups)
    return splits, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.scratch.mkdir(parents=True, exist_ok=True)
    splits, audit = load_splits(archive_path(args.scratch))
    matrices, metadata = {}, {}
    for split, rows in splits.items():
        feature_rows, metadata[split] = [], []
        for idx, sentence1, sentence2, label in rows:
            bag, order, role, same = features(sentence1, sentence2)
            feature_rows.append(bag + order + role)
            metadata[split].append((idx, label, same))
        matrices[split] = np.asarray(feature_rows)
        print(f"Featured {split}: {len(rows)}", flush=True)
    cols = {"bag": len(bag), "order": len(bag)+len(order),
            "role": len(bag)+len(order)+len(role)}
    scores = {split: {} for split in ("dev", "test")}
    for model, limit in cols.items():
        clf = HistGradientBoostingClassifier(learning_rate=0.08, max_iter=150,
                                             max_leaf_nodes=15, min_samples_leaf=30,
                                             l2_regularization=1.0, random_state=417,
                                             early_stopping=False)
        clf.fit(matrices["train"][:, :limit], [m[1] for m in metadata["train"]])
        for split in scores:
            probs = clf.predict_proba(matrices[split][:, :limit])[:, 1]
            scores[split][model] = np.rint(1_000_000 * probs).astype(int)
    # Deterministic gzip including its timestamp and filename.
    with (args.out / "scores.tsv.gz").open("wb") as output:
        with gzip.GzipFile(fileobj=output, filename="", mode="wb", mtime=0) as gz:
            gz.write(b"split\tid\tlabel\tsame_bag\tbag\torder\trole\n")
            for split in scores:
                for i, (idx, label, same) in enumerate(metadata[split]):
                    values = [split, idx, label, same] + [scores[split][m][i] for m in cols]
                    gz.write(("\t".join(map(str, values)) + "\n").encode())
    (args.out / "split-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print("Wrote scores and split audit", flush=True)


if __name__ == "__main__":
    main()
