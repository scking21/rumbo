"""Independently check raw pairing, lexical decisions and controls without model libraries."""

import argparse
import hashlib
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

# Replaying the vocabulary uses the scorer's declared, released stopword list.
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS


def normalize(text):
    return " ".join(re.findall(r"[^\W_]+", text.replace("’", "'").casefold()))


def identifier(row):
    return f"{row['QuAC_dialog_id']}:{row['Question_no']}"


def hash_key(value):
    return hashlib.sha256(value.encode()).hexdigest()


def get_matrix(train, test):
    titles = {normalize(r["History"][0]) for r in test}
    docs = defaultdict(set)
    for r in train:
        if normalize(r["History"][0]) not in titles:
            docs[r["QuAC_dialog_id"]].update([r["Question"], *r["History"]])
    token_re = re.compile(r"(?u)\b\w\w+\b")
    df = Counter()
    n = 0
    for texts in docs.values():
        for text in texts:
            tokens = set(token_re.findall(text.lower())) - ENGLISH_STOP_WORDS
            df.update(tokens)
            n += 1
    cache = {}
    def vector(text):
        if text not in cache:
            tf = Counter(t for t in token_re.findall(text.lower()) if t in df)
            vals = {t: (1 + math.log(count)) * (1 + math.log((1 + n) / (1 + df[t]))) for t, count in tf.items()}
            length = math.sqrt(sum(x*x for x in vals.values()))
            cache[text] = {t:x/length for t,x in vals.items()}
        return cache[text]
    def cosine(a, b):
        av, bv = vector(a), vector(b)
        return sum(v * bv.get(t, 0) for t, v in av.items())
    return cosine


def independently_score(r, donor, reference, cosine):
    history = r["History"]
    query = cosine(normalize(r["Question"]), reference)
    title = query + sum(cosine(piece, reference) for piece in history[:2]) / 2
    uq = max(cosine(s, reference) for s in history[2::2]) / 2
    ans = max(cosine(s, reference) for s in history[3::2]) / 2
    dq = max(cosine(s, reference) for s in donor["History"][2::2]) / 2
    da = max(cosine(s, reference) for s in donor["History"][3::2]) / 2
    return dict(current=query, title=title, full=title+uq+ans, user=title+uq,
                answer=title+ans, recent=title+sum(cosine(s,reference) for s in history[-2:])/2,
                off_user=title+dq+ans, off_both=title+dq+da,
                no_metadata_full=query+uq+ans, no_metadata_user=query+uq)


def check(cache, results):
    source = cache / "CANARD_Release.zip"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == "ec5fa4c580b5b3759401d691d6035fdc5caf5c481d4a735410e86b8664288110"
    with zipfile.ZipFile(source) as z:
        train, test = [json.loads(z.read(f"CANARD_Release/{s}.json")) for s in ("train", "test")]
    cosine = get_matrix(train, test)
    original = {identifier(r): r for r in test}
    cases = json.loads((results / "cases.json").read_text())
    semantic = json.loads((results / "semantic-cases.json").read_text())
    assert [(r["pair"], r["target"], r["donor"]) for r in cases] == [(r["pair"], r["target"], r["donor"]) for r in semantic]
    assert len({original[r["target"]]["QuAC_dialog_id"] for r in cases}) == len(cases)
    assert all(count==2 for count in Counter(r["pair"] for r in cases).values())
    for row in cases:
        target, donor = [original[row[k]] for k in ("target","donor")]
        assert normalize(target["Question"]) == normalize(donor["Question"])
        assert normalize(target["History"][0]) != normalize(donor["History"][0])
        assert target["Question_no"] > 1 and donor["Question_no"] > 1
        assert normalize(target["Rewrite"]) != normalize(donor["Rewrite"])
        left = independently_score(target, donor, target["Rewrite"], cosine)
        right = independently_score(target, donor, donor["Rewrite"], cosine)
        tied_winner = hash_key("CANARD-options-20261202|"+row["target"]) < hash_key("CANARD-options-20261202|"+row["donor"])
        for model in left:
            margin = left[model] - right[model]
            assert abs(margin - row["gold_minus_alternative_scores"][model]) < 2e-9
            assert (tied_winner if abs(margin) <= 1e-12 else margin > 0) == row["correct"][model]
    for fname, dataset in [("summary.json", cases), ("semantic-summary.json", semantic)]:
        s = json.loads((results / fname).read_text())
        for group, row in s["outcomes"].items():
            subset = dataset if group == "all" else [r for r in dataset if r["flags"][group]]
            assert row["n"] == len(subset)
            assert row["correct"] == {m:sum(r["correct"][m] for r in subset) for m in row["correct"]}
    print(f"Verified source pairing, {len(cases) * 10} primary margins and choices, and aggregate counts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    check(args.cache, args.results)
