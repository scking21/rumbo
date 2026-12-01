"""Rebuild held-out predictions using only the standard library."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from heapq import nsmallest
from io import StringIO
import json
import math
from pathlib import Path
import re
import tarfile
import unicodedata

from score import ARMS, LABELS

ARCHIVE_HASH = "7df623fd2d300a4d235d6ee5bd396c9a28258d3a0ccb29abdb054506eba153f8"
MEMBER_HASH = {
    "en-US": "c70f75c6a543a26e249ec383df67733ad9b1066f6c0406c2e04a3f03356e407e",
    "es-ES": "310462a79fa181ff83c643a8d356c7b8155fd37a25e80a77ba3ca9b29305c4a5",
}
HERE = Path(__file__).resolve().parent


def source(archive_path):
    if sha256(archive_path.read_bytes()).hexdigest() != ARCHIVE_HASH:
        raise ValueError("Archive hash differs from the official MASSIVE 1.0 release")
    meta = {}
    texts = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        for locale, digest in MEMBER_HASH.items():
            raw = archive.extractfile(f"1.0/data/{locale}.jsonl").read()
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f"Unexpected {locale} source hash")
            utterances = {}
            for line in raw.splitlines():
                row = json.loads(line)
                key = int(row["id"])
                if key in utterances:
                    raise ValueError(f"Duplicate {locale} ID {key}")
                utterances[key] = row["utt"]
                if locale == "en-US":
                    meta[key] = row["partition"], row["intent"]
                elif row["partition"] != meta[key][0]:
                    raise ValueError(f"Split disagreement for ID {key}")
            texts[locale] = utterances
    if texts["en-US"].keys() != texts["es-ES"].keys():
        raise ValueError("Parallel locale IDs differ")
    return meta, texts["en-US"], texts["es-ES"]


def ordered_ids(ids, salt):
    return sorted(ids, key=lambda i: sha256(f"rumbo-massive-1/{salt}/{i}".encode()).digest())


def split(meta):
    training = {i for i, (part, _) in meta.items() if part == "train"}
    bridge = ordered_ids(training, "bridge")[:2048]
    remaining = training.difference(bridge)
    memory = []
    for label in LABELS:
        eligible = [i for i in remaining if meta[i][1] == label]
        chosen = ordered_ids(eligible, "memory")[:32]
        if len(chosen) != 32:
            raise ValueError(f"Insufficient training rows for {label}")
        memory.extend(chosen)
    test = sorted(i for i, (part, lab) in meta.items() if part == "test" and lab in LABELS)
    if set(memory) & set(bridge) or training.intersection(test):
        raise ValueError("Train/test or bridge/memory ID overlap")
    return bridge, memory, test


def words(text):
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", plain)


def features(text):
    out = set()
    for token in words(text):
        out.add("w=" + token)
        padded = "^" + token + "$"
        for i in range(len(padded) - 2):
            out.add("c=" + padded[i:i + 3])
    return sorted(out)


class Index:
    """Binary term counts; cosine comparisons use only this index's vocabulary."""

    def __init__(self, texts, ids):
        self.postings = defaultdict(list)
        docs = {i: features(texts[i]) for i in ids}
        df = Counter(f for vector in docs.values() for f in vector)
        self.idf = {f: 1 + math.log((1 + len(ids)) / (1 + n)) for f, n in df.items()}
        for i, vector in docs.items():
            norm = math.sqrt(sum(self.idf[f] ** 2 for f in vector))
            for f in vector:
                self.postings[f].append((i, self.idf[f] ** 2 / norm))

    def nearest(self, text):
        scores = defaultdict(float)
        terms = [f for f in features(text) if f in self.idf]
        if not terms:
            return []
        norm = math.sqrt(sum(self.idf[f] ** 2 for f in terms))
        for term in terms:
            for i, weight in self.postings[term]:
                scores[i] += weight
        ids = nsmallest(5, scores, key=lambda i: (-scores[i], i))
        return [(i, scores[i] / norm) for i in ids]


def vote(neighbors, label_of):
    tally = Counter()
    for i, score in neighbors:
        tally[label_of[i]] += score
    return tally


def distribution(tally):
    total = sum(tally.values())
    return {lab: count / total for lab, count in tally.items()}


def best(tally):
    return min(tally, key=lambda lab: (-tally[lab], lab), default="?")


def via_pairs(neighbors, distributions):
    tally = Counter()
    for i, sim in neighbors:
        for label, weight in distributions[i].items():
            tally[label] += sim * weight
    return best(tally)


def evaluate(path):
    meta, english, spanish = source(path)
    bridge, memory, test = split(meta)
    labels = {i: meta[i][1] for i in memory}
    en_memory = Index(english, memory)
    es_memory = Index(spanish, memory)
    aligned = Index(spanish, bridge)
    distributions = {i: distribution(vote(en_memory.nearest(english[i]), labels)) for i in bridge}
    shifted = {i: distributions[bridge[(j + 1) % len(bridge)]] for j, i in enumerate(bridge)}
    fitted = bridge + memory
    seen_en = {tuple(words(english[i])) for i in fitted}
    seen_es = {tuple(words(spanish[i])) for i in fitted}
    output = StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(["id", "gold", "seen_surface", *ARMS, "nearest_pair_id", "nearest_pair_gold"])
    for i in test:
        en = best(vote(en_memory.nearest(english[i]), labels))
        direct = best(vote(en_memory.nearest(spanish[i]), labels))
        target = best(vote(es_memory.nearest(spanish[i]), labels))
        neighbors = aligned.nearest(spanish[i])
        pivot = via_pairs(neighbors, distributions)
        permuted = via_pairs(neighbors, shifted)
        seen = tuple(words(english[i])) in seen_en or tuple(words(spanish[i])) in seen_es
        # Use the paired training row's label only for retrospective error analysis.
        nearest_id = neighbors[0][0] if neighbors else None
        nearest_gold = meta[nearest_id][1] if nearest_id is not None else "?"
        writer.writerow([i, meta[i][1], int(seen), en, direct, pivot, permuted, target,
                         nearest_id, nearest_gold])
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Official 1.0 .tar.gz")
    parser.add_argument("--output", type=Path, help="Write rebuilt predictions to this path")
    args = parser.parse_args()
    predictions = evaluate(args.archive)
    if args.output:
        args.output.write_text(predictions, encoding="utf-8")
    else:
        if predictions != (HERE / "predictions.tsv").read_text(encoding="utf-8"):
            raise SystemExit("Prediction replay differs from predictions.tsv")
        print("Verified all held-out labels, overlap flags and predictions.")
