"""Recheck AddOneSent exclusions using the original files and an exhaustive donor search."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import string

os.environ["TOKENIZERS_PARALLELISM"] = "false"
from tokenizers import Tokenizer


STUDY = Path(__file__).resolve().parents[1]
STOP_WORDS = frozenset("""
    a an the of and or in on at is are am was were be been being have has had do does did
    doesn't can could may might shall should will would must to for from with by as into during through
    before after between over per than that these this those it its their they them his her he she we you
    your who whom whose what which where when how why much many during most more name called known s
""".split())
SENTENCE = re.compile(r"^[A-Z].*?[.!?](?=\s+[A-Z]|\s*\Z)")
ABBREVIATION = re.compile(r"(?:\b(?:Mr|Ms|Mrs|Dr|St|Prof|Gen|Sr|Jr|Mt|vs|etc)|\b[A-Z](?:\.[A-Z])*)\.$")


def verify(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked_bytes(path, digest):
    raw = path.read_bytes()
    verify(sha(raw) == digest, f"Unexpected digest for {path.name}")
    return raw


def normalize(s):
    no_punctuation = s.lower().translate(str.maketrans("", "", string.punctuation))
    return " ".join(re.sub(r"\b(?:a|an|the)\b", " ", no_punctuation).split())


def content_words(text):
    return set(re.findall(r"[^\W_]+", text.casefold())) - STOP_WORDS


def load_records(data):
    indexed = {}
    for article in data["data"]:
        for paragraph in article["paragraphs"]:
            for item in paragraph["qas"]:
                key = item["id"]
                verify(key not in indexed, f"Duplicate {key}")
                indexed[key] = (article["title"], paragraph["context"], item)
    return indexed


def make_pool(data):
    seen = set()
    pool = []
    for article in data["data"]:
        for paragraph in article["paragraphs"]:
            passage = paragraph["context"]
            if not paragraph["qas"] or passage in seen:
                continue
            seen.add(passage)
            matched = SENTENCE.match(passage)
            if matched:
                sentence = matched.group()
                if len(re.findall(r"\w+", sentence)) >= 4 and not ABBREVIATION.search(sentence):
                    pool.append((article["title"], sentence, content_words(sentence),
                                 " " + normalize(sentence) + " "))
    return pool


def exhaustive(pool, tokenizer, source, target_length):
    title, clean, item = source
    question = item["question"]
    forbidden = content_words(question)
    gold = set()
    for answer in item["answers"]:
        forbidden.update(content_words(answer["text"]))
        answer_string = normalize(answer["text"])
        if answer_string:
            gold.add(" " + answer_string + " ")

    different_article = 0
    after_overlap = 0
    within_limit = 0
    feasible = 0
    closest = None
    for donor_title, sentence, word_set, padded in pool:
        if donor_title == title:
            continue
        different_article += 1
        if forbidden.intersection(word_set) or any(answer in padded for answer in gold):
            continue
        after_overlap += 1
        # Encode the full input even when the donor's standalone length looks implausible.
        encoded = len(tokenizer.encode(question, clean + " " + sentence).ids)
        if encoded <= 512:
            within_limit += 1
            delta = abs(target_length - encoded)
            closest = min(closest, delta) if closest is not None else delta
            feasible += int(delta <= 2)
    return {"different_article": different_article, "after_word_and_gold_exclusions": after_overlap,
            "within_512": within_limit, "minimum_absolute_full_length_difference": closest,
            "feasible_donors": feasible}


def audit(input_directory, tokenizer_file):
    frozen = json.loads((STUDY / "evidence/freeze.json").read_bytes())
    panel_bytes = checked_bytes(STUDY / "evidence/panel.jsonl", frozen["manifest_sha256"])
    panel = {r["id"]: r for r in map(json.loads, panel_bytes.splitlines())}
    spec = json.loads((STUDY / "inputs.json").read_bytes())
    source = {}
    for name in ("dev-v1.1.json", "AddOneSent.json"):
        source[name] = json.loads(checked_bytes(input_directory / name, spec[name]["sha256"]))
    tokenizer_digest = json.loads((STUDY.parent / "answerability/inputs.json").read_bytes())["tokenizer.json"]["sha256"]
    tokenizer = Tokenizer.from_str(checked_bytes(tokenizer_file, tokenizer_digest).decode())
    tokenizer.no_padding()
    tokenizer.no_truncation()
    clean_data = load_records(source["dev-v1.1.json"])
    one = load_records(source["AddOneSent.json"])
    pool = make_pool(source["dev-v1.1.json"])
    verify(len(pool) == frozen["counts"]["donor_sentence_pool_size"], "Unexpected donor pool size")
    variant_ids = {key for key in one if "-" in key}
    published_ids = {v["id"] for r in panel.values() for v in r["variants"] if v["one"]}
    verify(variant_ids == published_ids, "AddOneSent variant IDs differ from frozen manifest")
    results = []
    for key in sorted(variant_ids):
        root = key.split("-", 1)[0]
        title, clean, clean_item = clean_data[root]
        variant_article, authored, variant_item = one[key]
        item = next(v for v in panel[root]["variants"] if v["id"] == key)
        question = clean_item["question"]
        verify(title == variant_article and question == variant_item["question"] and
               clean_item["answers"] == variant_item["answers"], f"Source mismatch for {key}")
        verify(authored.startswith(clean + " "), f"Source prefix mismatch for {key}")
        clean_tokens = len(tokenizer.encode(question, clean).ids)
        authored_tokens = len(tokenizer.encode(question, authored).ids)
        verify(clean_tokens == panel[root]["clean_tokens"] and authored_tokens == item["authored_tokens"],
               f"Token count mismatch for {key}")
        oversized = max(clean_tokens, authored_tokens) > 512
        verify(oversized == (item["status"] == "over_512"), f"Length exclusion mismatch for {key}")
        if item["status"] == "eligible":
            continue
        row = {"id": key, "status": item["status"], "clean_tokens": clean_tokens, "authored_tokens": authored_tokens}
        if not oversized:
            verify(item["status"] == "no_eligible_control", "Unexpected status")
            row.update(exhaustive(pool, tokenizer, clean_data[root], authored_tokens))
            verify(row["feasible_donors"] == 0, f"Found a feasible donor excluded for {key}")
        results.append(row)
    return {"manifest_sha256": frozen["manifest_sha256"], "tokenizer_sha256": tokenizer_digest,
            "source_sha256": {name: spec[name]["sha256"] for name in source},
            "addonesent_variants": len(variant_ids), "donor_pool": len(pool), "excluded": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.inputs, args.tokenizer), indent=2, sort_keys=True))
