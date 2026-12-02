#!/usr/bin/env python3
"""Verify the Qulac reconstruction and scores. The report contains only codes and counts."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha1, sha256
import json
import math
from pathlib import Path
import re
import string
import subprocess
import sys
import tempfile
from urllib.request import urlopen


COMMIT = "89d156280b75b2107bec9d719bfcbab76e54ce96"
URL = f"https://raw.githubusercontent.com/aliannejadi/qulac/{COMMIT}/data/qulac/qulac.json"
DIGEST = "da3c775efcb88e0cb48a530445812ee2a896d36b443459c7847cfdcef8024838"
GIT_BLOB = "64a60ea7d3c423b84772abb474384e2fd5f6b6fa"
STOP = frozenset("a an and are as at be by can do does for from how i in is it me my of on or that the there they this to what where which with would you your".split())
LETTERS = string.ascii_uppercase


def check(test, label):
    if not test:
        raise ValueError(label)


def read_json(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def codes(path, width):
    lines = path.read_bytes().decode("ascii").splitlines()
    items = [line.split() for line in lines]
    check(all(len(item) == width for item in items), f"code format {path.name}")
    ids = [item[0] for item in items]
    check(len(set(ids)) == len(ids), f"duplicate ID {path.name}")
    return {item[0]: item[1:] for item in items}


def table_matches(path, expected, key):
    with path.open(newline="") as source:
        observed = list(csv.DictReader(source))
    def sorted_strings(rows):
        return sorted(({k: str(v) for k, v in r.items()} for r in rows), key=lambda r: r[key])
    check(sorted_strings(observed) == sorted_strings(expected), f"CSV mismatch {path.name}")


def lexical_code(packet):
    # Use dense vectors with a sorted vocabulary. Query normalization is common to all
    # choices, so it can be omitted without affecting the argmax.
    def tokens(value):
        return [token for token in re.findall("[a-z0-9]+", value.casefold()) if token not in STOP]
    choices = {label: Counter(tokens(text)) for label, text in packet["options"].items()}
    words = sorted(set().union(*choices.values()))
    evidence = Counter(tokens(packet["query"]) + tokens(packet["question"]) + tokens(packet.get("reply", "")) * 2)
    weights = [1 + math.log((len(choices) + 1) / (1 + sum(word in d for d in choices.values()))) for word in words]
    question_vector = [evidence[word] * weight for word, weight in zip(words, weights)]
    scores = {}
    for label, counts in choices.items():
        vector = [counts[word] * weight for word, weight in zip(words, weights)]
        norm = math.sqrt(math.fsum(x * x for x in vector))
        scores[label] = math.fsum(x * y for x, y in zip(vector, question_vector)) / norm if norm else 0
    return max(scores, key=scores.get)


def pair_counts(pairs, method):
    cells = Counter()
    topics = defaultdict(list)
    for retained, withheld in pairs:
        r = int(retained[method] == retained["gold"])
        w = int(withheld[method] == withheld["gold"])
        cells[r, w] += 1
        topics[retained["topic_id"]].append(r - w)
    check(all(len(d) == 2 for d in topics.values()), "two matched differences per topic")
    differences = [sum(d) / len(d) for d in topics.values()]
    return dict(
        targets=len(pairs), topics=len(topics),
        retained_hits=cells[1, 0] + cells[1, 1], withheld_hits=cells[0, 1] + cells[1, 1],
        gain_targets=cells[1, 0], loss_targets=cells[0, 1],
        both_correct_targets=cells[1, 1], both_wrong_targets=cells[0, 0],
        improved_topics=sum(x > 0 for x in differences), worse_topics=sum(x < 0 for x in differences),
        tied_topics=differences.count(0), mean_paired_topic_gain=round(sum(differences) / len(differences), 6),
    )


def warrant_counts(rows):
    def count(predicate):
        return sum(bool(predicate(r)) for r in rows)
    return dict(
        n=len(rows), abstains=count(lambda r: r["warranted"] == "?"),
        warranted_gold=count(lambda r: r["warranted"] == r["gold"]),
        wrong_commitments=count(lambda r: r["warranted"] not in (r["gold"], "?")),
        mechanically_indeterminate=count(lambda r: r["mechanically_indeterminate"]),
        mechanical_abstains=count(lambda r: r["mechanically_indeterminate"] and r["warranted"] == "?"),
        all_expected_abstain=count(lambda r: r["warrant_expected"] == "?"),
        expected_abstain_matched=count(lambda r: r["warranted"] == r["warrant_expected"] == "?"),
        expected_unique=count(lambda r: r["warrant_expected"] != "?"),
        unique_matched=count(lambda r: r["warranted"] == r["warrant_expected"] != "?"),
        analyst_unique_disagrees_gold=count(lambda r: r["warrant_expected"] not in (r["gold"], "?")),
        evidence_aligned=count(lambda r: r["warranted"] == r["warrant_expected"]),
        invalid_forced=count(lambda r: r["forced"] == "!"), invalid_warranted=count(lambda r: r["warranted"] == "!"),
    )


def verify(a, fresh):
    package = Path(__file__).resolve().parent
    source = a.dataset.read_bytes()
    check(sha256(source).hexdigest() == DIGEST, "pinned data SHA-256")
    check(sha1(b"blob " + str(len(source)).encode() + b"\0" + source).hexdigest() == GIT_BLOB, "pinned Git blob")
    if a.check_remote:
        with urlopen(URL, timeout=40) as upstream:
            check(upstream.read() == source, "upstream/local byte equality")
    registration = read_json(package / "registration.json")
    check((registration["commit"], registration["qulac_json_sha256"]) == (COMMIT, DIGEST), "registration source")
    subprocess.run([sys.executable, str(package / "study.py"), str(a.dataset), str(fresh)], check=True)
    manifest = {}
    for line in (package / "freeze.sha256").read_text().splitlines():
        value, relative = line.split()
        parent, _, name = relative.partition("/")
        path = package / name if parent == "artifact" else fresh / Path(relative).name
        check(digest(path) == value, f"freeze mismatch {relative}")
        manifest[relative] = value
    files = sorted(p.name for p in fresh.iterdir())
    check(all(manifest.get("local/build/" + name) == digest(fresh / name) for name in files), "complete packet hash coverage")
    if a.original_build:
        check(files == sorted(p.name for p in a.original_build.iterdir()), "original build file set")
        for name in files:
            check((fresh / name).read_bytes() == (a.original_build / name).read_bytes(), "fresh replay bytes " + name)
    for name in ("cases.json", "frame-counts.json"):
        check((fresh / name).read_bytes() == (package / name).read_bytes(), f"public key bytes {name}")
    first = read_json(package / "first-freeze.json")
    check(digest(package / "score.py") == first["score_code_sha256"], "frozen scoring code SHA-256")
    data = json.loads(source)
    by_query = defaultdict(list)
    topic_facets = defaultdict(set)
    for index, source_id in data["topic_facet_question_id"].items():
        topic, facet = data["topic_id"][index], data["facet_id"][index]
        parts = source_id.split("-")
        check(parts[:2] == [str(topic), str(facet)], "source topic-facet ID")
        topic_facets[topic].add(facet)
        by_query[topic, parts[-1]].append(index)
    seats, receipt = {}, {}
    for seat in range(4):
        entries = read_json(fresh / f"packet-{seat}.json")
        name = f"first-{seat}.txt"
        raw_path = package / "first" / name
        check(digest(raw_path) == first["raw_sha256"][name], "frozen first bytes " + name)
        raw = codes(raw_path, 3)
        check(list(raw) == [entry["id"] for entry in entries], "complete reader responses in packet order")
        for entry in entries:
            i = entry["id"]
            check(i not in seats, "global reader ID uniqueness")
            seats[i] = (seat, entry)
            receipt[i] = raw[i]
    analyst = {entry["id"]: entry for entry in read_json(fresh / "analyst.json")}
    support = codes(package / "support-input.txt", 2)
    check(set(analyst) == set(support) and len(support) == 32, "all analyst codes")
    rows, pairs, collisions, counterexamples, exposure, normalized = [], [], {}, [], Counter(), []
    cases = read_json(fresh / "cases.json")
    for schedule, case in enumerate(cases):
        topic, qid = case["topic_id"], str(case["question_id"])
        indices = by_query[topic, qid]
        source_ids = {data["topic_facet_question_id"][i]: i for i in indices}
        fac_ids = case["option_facet_ids"]
        check(len(indices) == len(source_ids) == len(fac_ids) == len(set(fac_ids)) >= 3, "unique option coverage")
        check(set(fac_ids) == topic_facets[topic] == {data["facet_id"][i] for i in indices}, "all upstream facets")
        facets = {data["facet_id"][i]: data["facet_desc"][i] for i in indices}
        options = {LETTERS[pos]: facets[fid] for pos, fid in enumerate(fac_ids)}
        normalize = lambda value: " ".join(value.casefold().split())
        check(len({normalize(v) for v in options.values()}) == len(options), "distinct normalized options")
        check(len({(data["topic"][i], data["question"][i]) for i in indices}) == 1, "within-case text matching")
        chosen_replies = set()
        for target_index, target in enumerate(case["targets"]):
            uid = target["source_id"]
            i = source_ids[uid]
            question = {"query": data["topic"][i], "question": data["question"][i], "options": options}
            reply = data["answer"][i]
            gold = LETTERS[fac_ids.index(data["facet_id"][i])]
            check(gold == target["gold"], "upstream target gold")
            rivals = sorted(sid for sid, j in source_ids.items() if normalize(data["answer"][j]) == normalize(reply))
            check(rivals == target["same_answer_ids"], "normalized reply collision partners")
            chosen_replies.add(normalize(reply))
            if len(rivals) > 1:
                collisions[uid] = rivals
            aid = target["analyst_id"]
            check(analyst[aid] == dict(question, reply=reply, id=aid), "analyst packet content")
            expected_if_unique, = support[aid]
            check(expected_if_unique in options or expected_if_unique == "?", "analyst option validity")
            pair = {}
            for obs in target["observations"]:
                oid, condition = obs["id"], obs["condition"]
                seat, packet = seats[oid]
                check(seat == obs["seat"] and condition in ("R", "W") and condition not in pair, "assigned reader and condition")
                check(packet == dict(question, id=oid, **({"reply": reply} if condition == "R" else {})), "verbatim paired evidence")
                forced, warranted = receipt[oid]
                check(forced in options and (warranted in options or warranted == "?"), "reader option validity")
                mechanical = condition == "W" or len(rivals) > 1
                expected = "?" if mechanical else expected_if_unique
                lex = lexical_code(packet)
                check(lex == obs["lexical"], "independent TF-IDF rank")
                row = dict(
                    topic_id=topic, question_id=qid, source_id=uid, stratum=case["stratum"], id=oid,
                    seat=seat, condition=condition, gold=gold, forced=forced, warranted=warranted, lexical=lex,
                    forced_hit=int(forced == gold), lexical_hit=int(lex == gold), warranted_hit=int(warranted == gold),
                    abstained=int(warranted == "?"), collision=int(len(rivals) > 1), mechanically_indeterminate=int(mechanical),
                    analyst_retained=expected_if_unique, warrant_expected=expected, evidence_aligned=int(warranted == expected),
                )
                if condition == "R" and expected not in ("?", gold):
                    counterexamples.append(dict(source_id=uid, gold=gold, analyst=expected, warranted=warranted, forced=forced))
                rows.append(row)
                pair[condition] = row
                exposure[schedule // 4, seat, target_index, condition] += 1
                normalized.append(dict(id=oid, reader=seat, forced=forced, warranted=warranted))
            pairs.append((pair["R"], pair["W"]))
        check(len(chosen_replies) == 2, "two distinct target replies")
    check(len(cases) == 16 and len({r["topic_id"] for r in cases}) == 16, "16 distinct topics")
    check(len(rows) == len(seats) == len({r["id"] for r in rows}) == 64, "64 distinct observations")
    check(len(pairs) == len({r["source_id"] for r in rows}) == 32, "32 distinct target pairs")
    check(len(exposure) == 64 and set(exposure.values()) == {1}, "each role once per block and reader")
    check(len({(r["seat"], r["topic_id"]) for r in rows}) == 64, "each reader once per topic")
    summary = {}
    for stratum in ("all", "collision", "unrestricted"):
        subset = [p for p in pairs if stratum == "all" or p[0]["stratum"] == stratum]
        stats = {code: pair_counts(subset, method) for code, method in (("native", "forced"), ("lexical", "lexical"))}
        if stratum == "all":
            summary.update(stats)
        else:
            summary[stratum] = stats
    for condition in ("R", "W"):
        summary[condition] = warrant_counts([r for r in rows if r["condition"] == condition])
    scores = package / "scores"
    check(summary == read_json(scores / "summary.json"), "all paired, stratum and warrant summary fields")
    table_matches(scores / "observations.csv", rows, "id")
    table_matches(scores / "normalized-first.csv", normalized, "id")
    topic_rows = []
    for case in cases:
        topic = case["topic_id"]
        subset = [p for p in pairs if p[0]["topic_id"] == topic]
        record = dict(topic_id=topic, stratum=case["stratum"], R_rows=len(subset), W_rows=len(subset))
        for code, prefix in (("forced", ""), ("lexical", "lex_")):
            metric = pair_counts(subset, code)
            record.update({prefix + "R": metric["retained_hits"], prefix + "W": metric["withheld_hits"],
                           prefix + "delta": metric["mean_paired_topic_gain"]})
        topic_rows.append(record)
    table_matches(scores / "topics.csv", topic_rows, "topic_id")
    hashes = {p.name: digest(p) for p in scores.iterdir() if p.is_file()}
    return dict(
        assertions=dict(
            pinned_local_source_digest=True, pinned_remote_byte_match=True if a.check_remote else None,
            complete_frozen_reconstruction_hash_match=True,
            fresh_files_byte_equal_to_original=len(files) if a.original_build else None,
            public_key_bytes_verified=2, raw_reader_files_hash_verified=4,
            unique_topics=16, unique_target_pairs=32, unique_observations=64,
            valid_first_responses=64, complete_verbatim_pair_matches=32, upstream_gold_matches=32,
            independent_lexical_code_matches=64, unique_reader_topic_cells=64, balanced_reader_block_role_cells=64,
            all_observation_csv_cells_verified=True, all_topic_csv_cells_verified=True,
            all_normalized_first_csv_cells_verified=True, all_summary_fields_verified=True),
        source=dict(commit=COMMIT, bytes=len(source), sha256=DIGEST, git_blob=GIT_BLOB, url=URL),
        input_manifest_sha256=digest(package / "freeze.sha256"), fresh_files_sha256={name: digest(fresh / name) for name in files},
        frozen_first_sha256=first["raw_sha256"], score_files_sha256=hashes, scores=summary,
        retained_collision_target_to_equivalent_source_ids=collisions, retained_analyst_unique_gold_disagreements=counterexamples,
        retained_native_both_wrong_ids=sorted(r["source_id"] for r,w in pairs if r["forced"] != r["gold"] and w["forced"] != w["gold"]),
        native_loss_ids=sorted(r["source_id"] for r,w in pairs if r["forced"] != r["gold"] and w["forced"] == w["gold"]),
        lexical_loss_ids=sorted(r["source_id"] for r,w in pairs if r["lexical"] != r["gold"] and w["lexical"] == w["gold"]),
        discrepancies=[],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--original-build", type=Path)
    parser.add_argument("--check-remote", action="store_true")
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        report = verify(a, Path(temporary))
    content = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if a.out:
        a.out.write_text(content)
    else:
        sys.stdout.write(content)


if __name__ == "__main__":
    main()
