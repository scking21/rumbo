"""Measure source identification for matched CANARD questions with different human rewrites."""

import argparse
import hashlib
import itertools
import json
import re
import urllib.request
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.stats import binomtest
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer


SOURCE = "https://drum.lib.umd.edu/bitstreams/7bce2c7e-9df3-4134-a5cc-78d0784c5f45/download"
SOURCE_SHA = "ec5fa4c580b5b3759401d691d6035fdc5caf5c481d4a735410e86b8664288110"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def norm(text):
    return " ".join(re.findall(r"[^\W_]+", text.replace("’", "'").casefold()))


def tokens(text):
    return set(norm(text).split()) - ENGLISH_STOP_WORDS


def key(row):
    return f"{row['QuAC_dialog_id']}:{row['Question_no']}"


def get_rows(cache):
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "CANARD_Release.zip"
    if not path.is_file():
        with urllib.request.urlopen(SOURCE, timeout=90) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != SOURCE_SHA:
            raise ValueError("UMD download does not match the registered archive")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("Wrong archive")
    files = {}
    with zipfile.ZipFile(path) as archive:
        for part in ("train", "test"):
            rows = json.loads(archive.read(f"CANARD_Release/{part}.json"))
            if len({key(r) for r in rows}) != len(rows):
                raise ValueError("Duplicate dialogue/turn key")
            if any(len(r["History"]) != 2 * r["Question_no"] for r in rows):
                raise ValueError("History is inconsistent with the turn number")
            files[part] = rows
    return files["train"], files["test"]


def build_pairs(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["Question_no"] > 1 and norm(row["Question"]):
            groups[norm(row["Question"])].append(row)
    edges, eligible_dialogues = [], set()
    for group in groups.values():
        for left, right in itertools.combinations(group, 2):
            if (left["QuAC_dialog_id"] == right["QuAC_dialog_id"] or
                norm(left["History"][0]) == norm(right["History"][0]) or
                norm(left["Rewrite"]) == norm(right["Rewrite"])):
                continue
            a, b = sorted((left, right), key=key)
            pair_key = f"{key(a)}|{key(b)}"
            rank = digest("CANARD-pairs-20261202|" + pair_key)
            edges.append((rank, pair_key, a, b))
            eligible_dialogues.update((a["QuAC_dialog_id"], b["QuAC_dialog_id"]))
    used, pairs = set(), []
    for _, pair_key, left, right in sorted(edges, key=lambda edge: edge[:2]):
        ids = {left["QuAC_dialog_id"], right["QuAC_dialog_id"]}
        if used.isdisjoint(ids):
            pairs.append((pair_key, left, right))
            used.update(ids)
    counts = {
        "eligible_edges": len(edges),
        "candidate_dialogues_with_eligible_edge": len(eligible_dialogues),
        "selected_pairs": len(pairs),
        "selected_dialogues": len(used),
        "distinct_selected_questions": len({norm(left["Question"]) for _, left, _ in pairs}),
        "distinct_selected_titles": len({norm(r["History"][0]) for _, left, right in pairs for r in (left, right)}),
    }
    return pairs, counts


def features(train, test, pairs):
    test_titles = {norm(r["History"][0]) for r in test}
    documents = defaultdict(set)
    for row in train:
        if norm(row["History"][0]) not in test_titles:
            texts = documents[row["QuAC_dialog_id"]]
            texts.add(row["Question"])
            texts.update(row["History"])
    fit_texts = [text for dialog in sorted(documents) for text in sorted(documents[dialog])]
    vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True)
    vectorizer.fit(fit_texts)
    used = set()
    for _, left, right in pairs:
        for row in (left, right):
            used.update(row["History"])
            used.update((norm(row["Question"]), row["Rewrite"]))
    strings = sorted(used)
    lookup = {s: i for i, s in enumerate(strings)}
    matrix = vectorizer.transform(strings)

    @lru_cache(maxsize=None)
    def cosine(left, right):
        return float(matrix[lookup[left]].multiply(matrix[lookup[right]]).sum())

    info = {
        "train_dialogues_total": len({r["QuAC_dialog_id"] for r in train}),
        "train_dialogues_after_excluding_test_articles": len(documents),
        "train_document_count": len(fit_texts),
        "vocabulary_size": len(vectorizer.vocabulary_),
        "test_articles_total": len(test_titles),
        "test_dialogues_total": len({r["QuAC_dialog_id"] for r in test}),
        "test_rows_total": len(test),
    }
    return cosine, info


def scores(row, other, candidate, cosine):
    h, donor = row["History"], other["History"]
    current = cosine(norm(row["Question"]), candidate)
    title = current + 0.5 * (cosine(h[0], candidate) + cosine(h[1], candidate))

    def best(turns):
        return 0.5 * max(cosine(turn, candidate) for turn in turns)

    user = best(h[2::2])
    answer = best(h[3::2])
    off_user = best(donor[2::2])
    off_answer = best(donor[3::2])
    return {
        "current": current,
        "title": title,
        "recent": title + 0.5 * (cosine(h[-2], candidate) + cosine(h[-1], candidate)),
        "full": title + user + answer,
        "user": title + user,
        "answer": title + answer,
        "off_user": title + off_user + answer,
        "off_both": title + off_user + off_answer,
        "no_metadata_full": current + user + answer,
        "no_metadata_user": current + user,
    }


def flags(row):
    h = row["History"]
    additional = tokens(row["Rewrite"]) - tokens(row["Question"]) - tokens(h[0]) - tokens(h[1])
    user = set().union(*(tokens(text) for text in h[2::2]))
    answer = set().union(*(tokens(text) for text in h[3::2]))
    return {
        "user_supported": bool(additional & user),
        "user_exclusive": bool((additional & user) - answer),
        "answer_supported": bool(additional & answer),
        "answer_exclusive": bool((additional & answer) - user),
    }


def run_pairs(pairs, cosine):
    rows = []
    for pair_key, left, right in pairs:
        options = sorted([left, right], key=lambda r: digest("CANARD-options-20261202|" + key(r)))
        for row, partner in [(left, right), (right, left)]:
            option_scores = [scores(row, partner, opt["Rewrite"], cosine) for opt in options]
            gold = [key(opt) for opt in options].index(key(row))
            outcomes, margins = {}, {}
            for model in option_scores[0]:
                first, second = option_scores[0][model], option_scores[1][model]
                choice = int(second - first > 1e-12)
                outcomes[model] = int(choice == gold)
                margins[model] = round((first - second) * (1 if gold == 0 else -1), 10)
            rows.append({
                "pair": pair_key, "target": key(row), "donor": key(partner),
                "normalized_question_sha256": digest(norm(row["Question"])),
                "title_sha256": digest(norm(row["History"][0])),
                "turn": row["Question_no"],
                "flags": flags(row), "correct": outcomes, "gold_minus_alternative_scores": margins,
            })
    return rows


def summary(rows, counts):
    if not rows:
        raise ValueError("No eligible matched pairs")
    methods = list(rows[0]["correct"])
    groups = {"all": rows}
    for flag in rows[0]["flags"]:
        groups[flag] = [r for r in rows if r["flags"][flag]]
    result = {"frame": counts, "outcomes": {}}
    for name, group in groups.items():
        result["outcomes"][name] = {"n": len(group), "correct": {
            method: sum(r["correct"][method] for r in group) for method in methods}}
    by_pair = defaultdict(list)
    gains = losses = 0
    for row in rows:
        difference = row["correct"]["full"] - row["correct"]["title"]
        gains += difference == 1
        losses += difference == -1
        by_pair[row["pair"]].append(difference)
    assert all(len(values) == 2 for values in by_pair.values())
    diff = np.array([sum(values) / 2 for values in by_pair.values()])
    rng = np.random.default_rng(902811)
    boot = rng.choice(diff, size=(10000, len(diff)), replace=True).mean(axis=1)
    p, n = int((diff > 0).sum()), int((diff < 0).sum())
    result["full_minus_title"] = {
        "gain_cases": int(gains), "loss_cases": int(losses), "difference": float(diff.mean()),
        "paired_bootstrap_95": np.quantile(boot, [0.025, 0.975]).tolist(),
        "positive_pairs": p, "negative_pairs": n, "tied_pairs": len(diff) - p - n,
        "sign_test_two_sided": float(binomtest(p, p + n).pvalue) if p + n else 1.0,
    }
    frequencies = Counter(r["normalized_question_sha256"] for r in rows)
    result["max_cases_one_normalized_question"] = max(frequencies.values())
    return result


def main(cache, out):
    train, test = get_rows(cache)
    pairs, counts = build_pairs(test)
    cosine, fit = features(train, test, pairs)
    rows = run_pairs(pairs, cosine)
    metrics = summary(rows, {**counts, **fit})
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "cases.json", rows)
    write_json(out / "summary.json", metrics)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    main(args.cache, args.out)
