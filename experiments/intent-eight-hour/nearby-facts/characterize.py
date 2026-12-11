"""Summarize only input properties. Does not read predictions or model weights."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median

from panel import HERE, PRIOR, contains, load_source, norm, sha, words


def describe(rows):
    result = {"variants": len(rows)}
    for arm in ("authored","control"):
        values = [r[arm] for r in rows]
        overlaps = [v["shared_question_content_words"] for v in values]
        result[arm] = {
            "median_added_model_tokens": median(v["added_tokens"] for v in values),
            "min_max_added_model_tokens": [min(v["added_tokens"] for v in values), max(v["added_tokens"] for v in values)],
            "median_distinct_shared_question_content_words": median(overlaps),
            "any_shared_question_content_word": sum(n > 0 for n in overlaps),
            "any_complete_normalized_annotated_answer_in_addition": sum(v["any_gold"] for v in values)}
    result["control_minus_authored_tokens"] = dict(sorted(Counter(r["control"]["added_tokens"] - r["authored"]["added_tokens"] for r in rows).items()))
    return result


def characterize(inputs, earlier_source):
    orig, attack, _, _ = load_source(inputs)
    passages = {}
    for title, text, _ in orig.values():
        passages.setdefault(sha(text), (title,text))
    earlier_raw = earlier_source.read_bytes()
    earlier_spec = json.loads((PRIOR / "inputs.json").read_bytes())["dev-v2.0.json"]
    if sha(earlier_raw) != earlier_spec["sha256"]:
        raise ValueError("Earlier SQuAD2 source checksum mismatch")
    earlier_ids = {r["id"] for r in json.loads((PRIOR / "evidence/predictions.json").read_bytes()) if r["set"] == "squad2"}
    earlier_titles = {a["title"] for a in json.loads(earlier_raw)["data"]
                      for p in a["paragraphs"] for qa in p["qas"] if qa["id"] in earlier_ids}
    primary_titles = []
    selected = defaultdict(list)
    panel = HERE / "evidence/panel.jsonl"
    registration = json.loads((HERE / "evidence/freeze.json").read_bytes())
    if sha(panel.read_bytes()) != registration["manifest_sha256"]:
        raise ValueError("Panel checksum mismatch")
    for line in panel.read_bytes().splitlines():
        row = json.loads(line)
        title, original, q = orig[row["id"]]
        vq = words(q["question"])
        gold = [norm(a["text"]) for a in q["answers"]]
        for v in row["variants"]:
            if v["status"] != "eligible":
                continue
            donor_title, donor = passages[v["donor"]]
            if donor_title == title:
                raise ValueError("Donor title equals the original article")
            i,j = v["donor_offsets"]
            suffixes = {"authored": attack[v["id"]][1][len(original):], "control": donor[i:j]}
            metrics = {}
            for arm,suffix in suffixes.items():
                metrics[arm] = {"added_tokens":v[arm + "_tokens"] - row["clean_tokens"],
                                "any_gold":any(contains(norm(suffix), a) for a in gold),
                                "shared_question_content_words":len(words(suffix) & vq)}
            selected["all"].append(metrics)
            if v["one"]:
                selected["primary"].append(metrics)
                primary_titles.append(title)
    report = {name:describe(rows) for name,rows in selected.items()}
    report["earlier_article_overlap"] = {"earlier_articles":len(earlier_titles),
        "primary_articles":len(set(primary_titles)), "shared_articles":len(set(primary_titles) & earlier_titles),
        "primary_questions_in_shared_articles":sum(t in earlier_titles for t in primary_titles)}
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", required=True, type=Path)
    p.add_argument("--earlier-source", required=True, type=Path)
    args = p.parse_args()
    print(json.dumps(characterize(args.inputs, args.earlier_source), sort_keys=True, indent=2))
