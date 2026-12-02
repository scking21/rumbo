"""Repeat the registered ClariQ answer-swap document retrieval from public releases."""

import argparse
import csv
import hashlib
import json
import math
import pickle
import re
import shutil
import tarfile
import tempfile
import time
import urllib.request
from collections import Counter, defaultdict
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from statistics import fmean

from krovetzstemmer import Stemmer


REVISION = "46885a544581a0af8aff0681d29e4971807e2912"
PROTOCOL_HASH = "6258bbc74316fa321e794a4e49882c558a81b01310b1df981f8d98bb56caf706"
DATA = f"https://raw.githubusercontent.com/aliannejadi/ClariQ/{REVISION}/data/"
INDEXES = "https://ciir.cs.umass.edu/downloads/qulac/data/topic_indexes/"
BLOBS = {
    "dev.tsv": "f110eaff00fcdc32ae6e558f7e4161da96dc429c",
    "dev.qrel": "c7cab206ed8c3346ccd35a9e5c2bc09c1865a850",
    "top10k_docs_dict.pkl.tar.gz": "380f1f967a7349931ce7d3b82982c3e291778ad7",
}
SELECTORS = ("learned", "bm25", "generic")
ARMS = ("query", "question", "genuine", "swapped")
TOKEN = re.compile("[a-z0-9]+")
stemmer = Stemmer()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def fetch(cache, name, url, sources):
    path = cache / name
    if not path.is_file():
        for attempt in range(3):
            try:
                with tempfile.NamedTemporaryFile(dir=cache, delete=False) as out:
                    tmp = Path(out.name)
                    try:
                        with urllib.request.urlopen(url, timeout=120) as response:
                            shutil.copyfileobj(response, out)
                    except Exception:
                        tmp.unlink(missing_ok=True)
                        raise
                tmp.replace(path)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(1 + attempt)
    sources[name] = {"sha256": sha(path), "bytes": path.stat().st_size, "url": url}
    if name in BLOBS:
        blob = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
        with path.open("rb") as source:
            while block := source.read(1024 * 1024):
                blob.update(block)
        if blob.hexdigest() != BLOBS[name]:
            raise ValueError(f"File does not match the pinned Git blob: {name}")
        sources[name]["git_blob"] = blob.hexdigest()
    return path


class DataUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise ValueError(f"Unexpected executable type {module}.{name} in released data")


def read_archive(path, member_name):
    with tarfile.open(path) as archive:
        member = archive.getmember(member_name)
        if not member.isfile():
            raise ValueError(f"Archive member is not a regular file: {member_name}")
        with archive.extractfile(member) as stream:
            return DataUnpickler(stream).load()


def text_key(text):
    return " ".join(text.casefold().split())


def read_answers(tsv):
    queries, answers = {}, {}
    with tsv.open(encoding="utf-8", newline="") as handle:
        for i, row in enumerate(csv.DictReader(handle, delimiter="\t"), start=1):
            topic = int(row["topic_id"])
            query = row["initial_request"]
            if queries.setdefault(topic, query) != query:
                raise ValueError(f"Inconsistent request for {topic}")
            if row["question"].strip() and row["answer"].strip():
                key = (topic, row["question_id"], row["facet_id"])
                answers.setdefault(key, (row["question"], row["answer"], i))
    return queries, answers


def get_donor(topic, question, target, facets, answers):
    cell = answers.get((topic, question, target))
    if cell:
        for facet in sorted(facets):
            other = answers.get((topic, question, facet))
            if facet != target and other and text_key(cell[1]) != text_key(other[1]):
                return facet
    return None


def topic_key(topic):
    return digest(f"ClariQ-doc-swap-20261202|{topic}".encode())


@lru_cache(maxsize=None)
def tokens(text):
    return tuple(stemmer.stem(token) for token in TOKEN.findall(text.lower()))


def rank_queries(index, pool, requests):
    """Compute BM25 once per individual term, then sum the weights for each query."""
    bags = {tuple(sorted(Counter(tokens(request)).items())) for request in requests}
    query_terms = sorted({term for bag in bags for term, _ in bag})
    lengths = {doc: index[doc]["length"] for doc in pool}
    mean_length = fmean(lengths.values())
    n = len(pool)
    weights = {}
    for term in query_terms:
        postings = [(doc, index[doc]["terms"][term]) for doc in pool if term in index[doc]["terms"]]
        df = len(postings)
        if not df:
            continue
        idf = math.log1p((n - df + 0.5) / (df + 0.5))
        weights[term] = {
            doc: idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * lengths[doc] / mean_length))
            for doc, tf in postings
        }
    ranked = {}
    for bag in bags:
        scores = dict.fromkeys(pool, 0.0)
        for term, multiplicity in bag:
            for doc, weight in weights.get(term, {}).items():
                scores[doc] += multiplicity * weight
        top3 = sorted(scores, key=lambda doc: (-scores[doc], doc))[:3]
        ranked[bag] = [{"document_id": doc, "score": scores[doc]} for doc in top3]
    return {query: ranked[tuple(sorted(Counter(tokens(query)).items()))] for query in requests}


def choose_inputs(choice, answers, query):
    topic = choice["topic_id"]
    pending, requests = [], set()
    for selector in SELECTORS:
        question = choice["selectors"][selector]
        if question not in choice["candidates"]:
            raise ValueError(f"Selected question absent from frozen candidates: {topic} {selector}")
        for facet in sorted(choice["facets"]):
            row = {"topic_id": topic, "facet_id": facet, "selector": selector, "question_id": question}
            donor = get_donor(topic, question, facet, choice["facets"], answers)
            if donor is None:
                row.update(status="missing", reason="no_different_observed_donor_answer"
                           if (topic, question, facet) in answers else "missing_observed_target_answer")
                pending.append((row, {}))
                continue
            prompt, answer, answer_row = answers[(topic, question, facet)]
            other_prompt, wrong, wrong_row = answers[(topic, question, donor)]
            if prompt != other_prompt:
                raise ValueError(f"Question text disagrees between answer cells: {topic} {question}")
            prefix = query + " " + prompt
            arms = {"query": query, "question": prefix, "genuine": prefix + " " + answer,
                    "swapped": prefix + " " + wrong}
            row.update(donor_facet_id=donor, target_answer_data_row=answer_row,
                       donor_answer_data_row=wrong_row,
                       identical_token_bag=Counter(tokens(answer)) == Counter(tokens(wrong)))
            pending.append((row, arms))
            requests.update(arms.values())
    return pending, requests


def read_qrels(path):
    judgments = defaultdict(dict)
    conflicts, duplicates = 0, 0
    for line in path.read_text().splitlines():
        facet, _, doc, value = line.split()
        grade = int(value)
        if doc in judgments[facet]:
            duplicates += 1
            conflicts += grade != judgments[facet][doc]
            grade = max(grade, judgments[facet][doc])
        judgments[facet][doc] = grade
    return judgments, duplicates, conflicts


def dcg(grades):
    return sum(max(0, grade) / math.log2(i + 2) for i, grade in enumerate(grades))


def score_rows(pending, ranks, pool, qrels, facet_stats):
    rows = []
    for row, arms in pending:
        facet = row["facet_id"]
        judgments = qrels.get(facet, {})
        if facet not in facet_stats:
            relevant = {doc for doc, grade in judgments.items() if grade > 0}
            lines = "".join(f"{doc}\t{judgments[doc]}\n" for doc in sorted(judgments)).encode()
            facet_stats[facet] = {
                "topic_id": row["topic_id"], "judgments": len(judgments),
                "judged_positive_docs": len(relevant), "positive_docs_in_pool": len(relevant & pool),
                "judged_docs_in_pool": len(judgments.keys() & pool), "qrel_sha256": digest(lines),
                "ideal_dcg3": dcg(sorted(judgments.values(), reverse=True)[:3]),
            }
        ideal = facet_stats[facet]["ideal_dcg3"]
        if arms:
            row["status"] = "complete" if ideal else "missing"
            if not ideal:
                row["reason"] = "no_positive_qrel_ideal"
            row["arms"] = {}
            for arm, request in arms.items():
                top = ranks[request]
                docs = [item["document_id"] for item in top]
                value = dcg([judgments.get(doc, 0) for doc in docs])
                row["arms"][arm] = {"top3": top, "judged_top3": sum(d in judgments for d in docs),
                                    "ndcg3": value / ideal if ideal else None}
        rows.append(row)
    return rows


def contrast(values):
    wins = sum(x > 1e-12 for x in values)
    losses = sum(x < -1e-12 for x in values)
    decisive = wins + losses
    p = min(1.0, 2 * sum(math.comb(decisive, i) for i in range(min(wins, losses) + 1)) / 2**decisive)
    return {"mean": fmean(values) if values else None, "wins": wins, "losses": losses,
            "ties": len(values) - decisive, "sign_test_p": p if decisive else None}


def summarize(rows):
    complete = [row for row in rows if row["status"] == "complete"]
    by_selector = {}
    selector_table = {}
    for selector in SELECTORS:
        chosen = [r for r in complete if r["selector"] == selector]
        topics = sorted({r["topic_id"] for r in chosen})
        per_topic = {}
        table = {}
        for r in chosen:
            table[(r["topic_id"], r["facet_id"])] = r["arms"]["genuine"]["ndcg3"]
        selector_table[selector] = table
        for t in topics:
            facets = [r for r in chosen if r["topic_id"] == t]
            per_topic[t] = {a: fmean(r["arms"][a]["ndcg3"] for r in facets) for a in ARMS}
        by_selector[selector] = {
            "topic_count": len(topics), "complete_facets": len(chosen),
            "missing_rows": sum(r["selector"] == selector and r["status"] == "missing" for r in rows),
            "identical_token_bags": sum(r["identical_token_bag"] for r in chosen),
            "same_genuine_and_swapped_top3": sum(
                [d["document_id"] for d in r["arms"]["genuine"]["top3"]] ==
                [d["document_id"] for d in r["arms"]["swapped"]["top3"]] for r in chosen),
            "means": {a: fmean(per_topic[t][a] for t in topics) if topics else None for a in ARMS},
            "contrasts": {f"genuine_minus_{a}": contrast([v["genuine"] - v[a] for v in per_topic.values()])
                          for a in ("swapped", "question", "query")},
            "judged_top3": {a: sum(r["arms"][a]["judged_top3"] for r in chosen) for a in ARMS},
            "per_topic_means": per_topic,
        }
    comparisons = {}
    for left, right in (("learned", "bm25"), ("learned", "generic"), ("bm25", "generic")):
        a, b = selector_table[left], selector_table[right]
        pairs = sorted(a.keys() & b.keys())
        by_topic = defaultdict(list)
        for key in pairs:
            by_topic[key[0]].append(a[key] - b[key])
        comparisons[f"{left}_minus_{right}"] = {
            "shared_facets": len(pairs), "shared_topics": len(by_topic),
            **contrast([fmean(values) for values in by_topic.values()]),
        }
    return {"selectors": by_selector, "genuine_selector_comparisons": comparisons}


def read_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--choices", required=True, type=Path)
    parser.add_argument("--choices-sha256", required=True)
    return parser.parse_args()


def main():
    args = read_args()
    if version("KrovetzStemmer") != "0.8":
        raise ValueError("Install KrovetzStemmer==0.8")
    if sha(Path(__file__).with_name("SWAP-PROTOCOL.md")) != PROTOCOL_HASH:
        raise ValueError("Protocol digest mismatch")
    if sha(args.choices) != args.choices_sha256:
        raise ValueError("Frozen choices digest mismatch")
    choices = {r["topic_id"]: r for r in json.loads(args.choices.read_text())}
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    sources = {}
    tsv = fetch(args.cache, "dev.tsv", DATA + "dev.tsv", sources)
    top10k_file = "top10k_docs_dict.pkl.tar.gz"
    top10k = read_archive(fetch(args.cache, top10k_file, DATA + top10k_file, sources),
                          "top10k_docs_dict.pkl")
    catalog = fetch(args.cache, "catalog.html", INDEXES, sources)
    available = {int(key) for key in re.findall(r'href="(\d+)\.tar\.gz"', catalog.read_text())}
    if not available:
        raise ValueError("Empty Qulac index catalog")
    queries, answers = read_answers(tsv)
    selected, decisions = [], []
    qrels = None
    duplicates = conflicts = None
    rows, facet_stats = [], {}
    for topic in sorted(queries, key=topic_key):
        reason = None
        decision = {"topic_id": topic, "hash_order_key": topic_key(topic), "catalog_has_archive": topic in available}
        decisions.append(decision)
        if topic not in choices:
            reason = "outside_parent_choices"
        elif topic not in available:
            reason = "no_qulac_index"
        elif len(choices[topic]["facets"]) < 2:
            reason = "fewer_than_two_facets"
        else:
            pending, requests = choose_inputs(choices[topic], answers, queries[topic])
            if not requests:
                reason = "no_chosen_question_has_differing_observed_answers"
            elif len(selected) == 8:
                reason = "after_sample_cap_pool_unchecked"
        if reason:
            decision["status"] = reason
            continue
        archive_path = fetch(args.cache, f"{topic}.tar.gz", f"{INDEXES}{topic}.tar.gz", sources)
        index = read_archive(archive_path, f"{topic}.pkl")
        official = set(top10k.get(topic, []))
        pool = set(index) & official
        decision.update(index_docs=len(index), official_docs=len(official), shared_docs=len(pool),
                        pool_sha256=digest("".join(d + "\n" for d in sorted(pool)).encode()))
        if len(pool) < 100:
            decision["status"] = "insufficient_document_id_overlap"
            del index
            continue
        selected.append(topic)
        decision["status"] = "selected"
        print(f"Reranking topic {topic} ({len(pool)} documents)", flush=True)
        ranks = rank_queries(index, sorted(pool), requests)
        del index
        if qrels is None:
            path = fetch(args.cache, "dev.qrel", DATA + "dev.qrel", sources)
            qrels, duplicates, conflicts = read_qrels(path)
        rows.extend(score_rows(pending, ranks, pool, qrels, facet_stats))
    if not selected:
        raise ValueError("No eligible document pools")
    write(args.out / "rows.json", rows)
    write(args.out / "summary.json", summarize(rows))
    write(args.out / "sample.json", {"dev_topics": len(queries), "parent_choices": len(choices),
          "selected": selected, "decisions": decisions,
          "all_dev_topics_missing_catalog_index": sorted(set(queries) - available),
          "status_counts": dict(Counter(d["status"] for d in decisions))})
    write(args.out / "qrels.json", {"facet_statistics": facet_stats, "all_release_duplicates": duplicates,
                                    "all_release_conflicts": conflicts})
    write(args.out / "sources.json", {"protocol_sha256": PROTOCOL_HASH, "choices_sha256": args.choices_sha256,
          "clariq_commit": REVISION, "krovetzstemmer_sdist_sha256":
          "2a769ba02579220ff4ca9c97c674dbd9e6cae943b64388711a7b4f0b68e47b60", "sources": sources})


if __name__ == "__main__":
    main()
