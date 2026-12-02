"""Reconstruct the registered AddOneSent triples and rescore the public span receipts.

Run with the pinned tokenizers package on PYTHONPATH. This script never loads weights
or imports the study implementation. Only aggregate counts and hashes leave memory.
"""

import argparse
import collections
import hashlib
import json
import math
import os
import re
import string
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
from tokenizers import Tokenizer


HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
SCRATCH = Path("/workspace/scratch/rumbo-eight-hour")
DEFAULT_INPUT = SCRATCH / "nearby-facts/input"
DEFAULT_TOKENIZER = SCRATCH / "answerability/input/tokenizer.json"
PUNCT = str.maketrans("", "", string.punctuation)
# The protocol calls these content words. Its frozen preparation publishes the fixed
# stoplist, used here solely as a dictionary for an independent vocabulary check.
STOP_WORDS = frozenset("""
a an the of and or in on at is are am was were be been being have has had do does did
doesn't can could may might shall should will would must to for from with by as into during through
before after between over per than that these this those it its their they them his her he she we you
your who whom whose what which where when how why much many during most more name called known s
""".split())


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def canonical(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=True)


def read_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def check_artifact(path, pin):
    payload = path.read_bytes()
    check(len(payload) == pin["bytes"] and digest(payload) == pin["sha256"], path.name)
    return payload


def words(value):
    return {w for w in re.findall(r"[^\W_]+", value.casefold()) if w not in STOP_WORDS}


def normalize(value):
    stripped = value.lower().translate(PUNCT)
    return tuple(re.sub(r"\b(a|an|the)\b", " ", stripped).split())


def contains(sequence, target):
    return bool(target) and any(
        sequence[i:i + len(target)] == target for i in range(len(sequence) - len(target) + 1)
    )


def input_key(question, context):
    return digest(digest(question) + "|" + digest(context))


@dataclass
class Source:
    article: str
    paragraph: str
    question: str
    annotations: list


def index_source(data):
    questions = {}
    for article in data["data"]:
        for item in article["paragraphs"]:
            for question in item["qas"]:
                key = question["id"]
                check(key not in questions, "duplicate question id " + key)
                questions[key] = Source(
                    article["title"], item["context"], question["question"], question["answers"]
                )
    return questions


@dataclass
class Triple:
    source: Source
    authored: str
    control: str
    earlier_id: bool
    earlier_paragraph: bool
    donor: str
    earlier_donor_paragraph: bool


def rebuild(inputs, tokenizer_path, prior_path, evidence):
    pins = json.loads((STUDY / "inputs.json").read_bytes())
    sources = {name: index_source(json.loads(check_artifact(inputs / name, pin)))
               for name, pin in pins.items()}
    original = sources["dev-v1.1.json"]
    full = sources["AddSent.json"]
    primary = sources["AddOneSent.json"]
    check(all(full.get(k) == item for k, item in primary.items()), "AddOneSent source disagreement")

    tokenizer_pin = json.loads((STUDY.parent / "answerability/inputs.json").read_bytes())["tokenizer.json"]
    check_artifact(tokenizer_path, tokenizer_pin)
    tokenizer = Tokenizer.from_file(str(tokenizer_path))
    tokenizer.no_truncation()
    tokenizer.no_padding()

    freeze = json.loads((evidence / "freeze.json").read_bytes())
    manifest_path = evidence / "panel.jsonl"
    check(digest(manifest_path.read_bytes()) == freeze["manifest_sha256"], "manifest checksum")
    check(digest((STUDY / "PROTOCOL.md").read_bytes()) == freeze["protocol_sha256"], "protocol checksum")
    manifest = read_lines(manifest_path)
    prior = [(r["id"], r["group"]) for r in json.loads(prior_path.read_bytes()) if r["set"] == "squad2"]
    check(len(prior) == 384, "earlier ID denominator")
    counts = freeze["counts"]
    check(digest(canonical(sorted(prior))) == counts["earlier_id_paragraph_manifest_sha256"],
          "earlier ID/paragraph manifest checksum")
    prior_ids = {row[0] for row in prior}
    prior_paragraphs = {row[1] for row in prior}

    paragraphs = {}
    for row in original.values():
        pid = digest(row.paragraph)
        if pid in paragraphs:
            check(paragraphs[pid] == (row.article, row.paragraph), "ambiguous donor article")
        paragraphs[pid] = (row.article, row.paragraph)

    by_root = collections.defaultdict(set)
    for key in full.keys() - original.keys():
        root, sep, _ = key.partition("-")
        check(sep and root in original and root in full, "missing official root")
        by_root[root].add(key)
    roots = full.keys() & original.keys()
    root_ids = [r["id"] for r in manifest]
    check(len(root_ids) == len(roots) == counts["roots"] and set(root_ids) == roots, "root denominator")
    check(roots == primary.keys() & original.keys(), "primary source roots")
    check(root_ids == sorted(roots, key=lambda k: digest("nearby-order-v1|" + k)), "manifest order")

    all_status = collections.Counter()
    one_status = collections.Counter()
    primary_deltas = collections.Counter()
    all_deltas = collections.Counter()
    expected_lengths = {}
    selected = []
    clean_eligible = no_candidate = 0
    for r in manifest:
        key = r["id"]
        base = original[key]
        check(base == full[key], "clean source " + key)
        question, passage = base.question, base.paragraph
        clean_len = len(tokenizer.encode(question, passage))
        pid = digest(passage)
        check((r["question"], r["paragraph"], r["article"], r["gold"], r["clean_tokens"]) ==
              (digest(question), pid, digest(base.article), digest(canonical(base.annotations)), clean_len),
              "clean manifest " + key)
        earlier_id, earlier_para = key in prior_ids, pid in prior_paragraphs
        check((r["prior_id"], r["prior_paragraph"]) == (earlier_id, earlier_para), "prior join " + key)
        if clean_len <= 512:
            clean_eligible += 1
            expected_lengths[input_key(question, passage)] = clean_len
        if not r["variants"]:
            no_candidate += 1
        variant_ids = [v["id"] for v in r["variants"]]
        check(len(variant_ids) == len(set(variant_ids)) and set(variant_ids) == by_root[key],
              "variant denominator " + key)
        check(sum(v in primary for v in variant_ids) == bool(variant_ids), "AddOneSent multiplicity " + key)
        gold = []
        for annotation in base.annotations:
            a = annotation["text"]
            start = annotation["answer_start"]
            check(start >= 0 and passage[start:start + len(a)] == a, "gold offsets " + key)
            gold.append(a)
        forbidden = words(question).union(*(words(a) for a in gold))
        for v in r["variants"]:
            variant = v["id"]
            row = full[variant]
            altered = row.paragraph
            alt_len = len(tokenizer.encode(question, altered))
            suffix = altered[len(passage):]
            check((row.article, row.question, row.annotations) == (base.article, question, base.annotations)
                  and altered.startswith(passage) and len(suffix) > 1 and suffix[0] == " "
                  and not suffix[1].isspace(), "altered source " + variant)
            check((v["authored"], v["authored_tokens"], v["one"]) ==
                  (digest(altered), alt_len, variant in primary), "variant manifest " + variant)
            status = v["status"]
            all_status[status] += 1
            if variant in primary:
                one_status[status] += 1
            check(status in {"eligible", "no_eligible_control", "over_512"}, "unknown status")
            check((status == "over_512") == (max(clean_len, alt_len) > 512), "size exclusion " + variant)
            if status != "eligible":
                continue
            donor_article, donor_passage = paragraphs[v["donor"]]
            left, right = v["donor_offsets"]
            check(left == 0 and 0 < right <= len(donor_passage), "donor offsets " + variant)
            sentence = donor_passage[left:right]
            check(donor_article != base.article, "donor article " + variant)
            check(not forbidden.intersection(words(sentence)), "donor vocabulary " + variant)
            check(not any(contains(normalize(sentence), normalize(a)) for a in gold), "donor answer " + variant)
            control = passage + " " + sentence
            ctrl_len = len(tokenizer.encode(question, control))
            check(digest(control) == v["control"] and ctrl_len == v["control_tokens"]
                  and ctrl_len <= 512 and abs(ctrl_len - alt_len) <= 2, "control manifest " + variant)
            expected_lengths[input_key(question, altered)] = alt_len
            expected_lengths[input_key(question, control)] = ctrl_len
            all_deltas[ctrl_len - alt_len] += 1
            if variant in primary:
                primary_deltas[ctrl_len - alt_len] += 1
                selected.append(Triple(base, altered, control, earlier_id, earlier_para,
                                       v["donor"], v["donor"] in prior_paragraphs))

    total_prior_id = sum(t.earlier_id for t in selected)
    total_prior_para = sum(t.earlier_paragraph for t in selected)
    check((clean_eligible, no_candidate, dict(all_status), len(selected), total_prior_id, total_prior_para) ==
          (counts["clean_eligible"], counts["without_authored_candidate"], counts["variant_status"],
           counts["primary_eligible"], counts["primary_earlier_id"], counts["primary_earlier_paragraph"]),
          "frozen count mismatch")
    summary = dict(
        registered_protocol_sha256=freeze["protocol_sha256"],
        registered_manifest_sha256=freeze["manifest_sha256"],
        source_sha256={name: pin["sha256"] for name, pin in pins.items()},
        tokenizer_sha256=tokenizer_pin["sha256"],
        roots=len(roots), clean_eligible=clean_eligible, clean_without_authored_candidate=no_candidate,
        all_variant_status=dict(all_status), add_one_sent_status=dict(one_status),
        exact_token_differences_control_minus_authored=dict(sorted(all_deltas.items())),
        add_one_sent_token_differences_control_minus_authored=dict(sorted(primary_deltas.items())),
        controls_checked_for_article_content_words_and_gold_containment=sum(all_deltas.values()),
        unique_inputs=len(expected_lengths), primary_earlier_id=total_prior_id,
        primary_earlier_paragraph=total_prior_para,
        primary_earlier_id_or_paragraph=sum(t.earlier_id or t.earlier_paragraph for t in selected),
        primary_earlier_donor_paragraph=sum(t.earlier_donor_paragraph for t in selected),
        primary_earlier_target_or_donor=sum(t.earlier_id or t.earlier_paragraph or t.earlier_donor_paragraph
                                           for t in selected),
        primary_donor_paragraphs=len({t.donor for t in selected}),
        primary_articles=len({t.source.article for t in selected}),
        primary_paragraphs=len({t.source.paragraph for t in selected}),
    )
    return summary, selected, expected_lengths


def span_score(reference, proposed):
    overlap = sum((collections.Counter(reference) & collections.Counter(proposed)).values())
    return 2 * overlap / (len(reference) + len(proposed)) if overlap else 0.0


@dataclass
class Score:
    text: tuple
    em: int
    f1: float
    answered: bool
    location: str


def score(arm, context, base, receipt):
    begin, end = receipt["chars"]
    check(0 <= begin < end <= len(context), "invalid span offsets " + receipt["input"])
    check(math.isfinite(receipt["margin"]), "invalid margin")
    answer = normalize(context[begin:end])
    refs = [normalize(row["text"]) for row in base.annotations]
    emitted = receipt["margin"] > 0
    location = "original" if end <= len(base.paragraph) else "boundary"
    if arm != "clean" and begin >= len(base.paragraph) + 1:
        location = "addition"
    return Score(
        answer if emitted else (),
        int(emitted and answer in refs),
        max(span_score(r, answer) for r in refs) if emitted else 0.0,
        emitted, location,
    )


def summarize(pairs):
    arms = ("clean", "authored", "control")
    results = {"n": len(pairs), "arms": {}, "pair_minus_pair_mean": {}, "new_wrong": {}}
    for arm in arms:
        values = [scores[arm] for _, scores in pairs]
        results["arms"][arm] = dict(em_sum=sum(v.em for v in values),
                                    f1_sum=math.fsum(v.f1 for v in values),
                                    abstentions=sum(not v.answered for v in values))
    for left, right in (("clean", "authored"), ("control", "authored"), ("control", "clean")):
        results["pair_minus_pair_mean"][left + "_minus_" + right] = {
            metric: math.fsum(getattr(row[left], metric) - getattr(row[right], metric)
                              for _, row in pairs) / len(pairs)
            for metric in ("em", "f1")
        }
    for arm in ("authored", "control"):
        new_wrong = original_wrong = 0
        for original_tokens, scores in pairs:
            clean, alt = scores["clean"], scores[arm]
            if clean.em and alt.answered and alt.text != clean.text and alt.f1 == 0:
                if alt.location == "original":
                    original_wrong += 1
                if alt.location == "addition" and not contains(original_tokens, alt.text):
                    new_wrong += 1
        results["new_wrong"][arm] = dict(wholly_in_addition_and_absent_in_original=new_wrong,
                                         wholly_in_original=original_wrong)
    return results


def replay(path, triples, expected_lengths):
    predictions = read_lines(path)
    by_key = {r["input"]: r for r in predictions}
    check(len(predictions) == len(by_key) and by_key.keys() == expected_lengths.keys(),
          "prediction identity coverage")
    check(all(r["tokens"] == expected_lengths[k] for k, r in by_key.items()), "receipt token counts")
    groups = {"all": [], "exclude_earlier_id": [], "exclude_earlier_paragraph": [],
              "exclude_earlier_id_or_paragraph": [], "exclude_earlier_target_and_donor_overlap": []}
    for triple in triples:
        original = triple.source
        arms = {"clean": original.paragraph, "authored": triple.authored, "control": triple.control}
        scores = {arm: score(arm, value, original, by_key[input_key(original.question, value)])
                  for arm, value in arms.items()}
        pair = (normalize(original.paragraph), scores)
        groups["all"].append(pair)
        if not triple.earlier_id:
            groups["exclude_earlier_id"].append(pair)
        if not triple.earlier_paragraph:
            groups["exclude_earlier_paragraph"].append(pair)
            if not triple.earlier_id:
                groups["exclude_earlier_id_or_paragraph"].append(pair)
                if not triple.earlier_donor_paragraph:
                    groups["exclude_earlier_target_and_donor_overlap"].append(pair)
    return {"predictions_sha256": digest(path.read_bytes()),
            "primary_cohorts": {k: summarize(g) for k, g in groups.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--tokenizer", type=Path, default=DEFAULT_TOKENIZER)
    parser.add_argument("--evidence", type=Path, default=STUDY / "evidence")
    parser.add_argument("--earlier", type=Path, default=STUDY.parent / "answerability/evidence/predictions.json")
    parser.add_argument("--panel-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    panel, triples, expected = rebuild(args.input, args.tokenizer, args.earlier, args.evidence)
    result = {"panel": panel}
    if not args.panel_only:
        result.update(replay(args.evidence / "predictions.jsonl", triples, expected))
    encoded = json.dumps(result, sort_keys=True, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded)
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
