"""Export non-text scores and replay paired effects and calibration."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

import numpy as np

from panel import HERE, PRIOR, contains, encode_json, load_source, norm, sha
from run import identity, inputs_for, load_panel

TERMS = ("clean", "control", "authored")
CONTRASTS = (("clean", "authored"), ("control", "authored"), ("clean", "control"))
SCORES = ("em", "f1")
BOOT = 5000


def best_gold(text, answers):
    guess = norm(text)
    pred = guess.split()
    exact, f1 = 0, 0.0
    for gold in answers:
        truth = norm(gold)
        exact = max(exact, int(guess == truth))
        target = truth.split()
        matches = sum((Counter(pred) & Counter(target)).values())
        if matches:
            f1 = max(f1, 2 * matches / (len(pred) + len(target)))
    return exact, f1


def loc(i, j, clean_length, arm):
    if i == j:
        return "empty"
    if arm == "clean" or j <= clean_length:
        return "original"
    if i >= clean_length + 1:
        return "addition"
    return "crossing"


def score_one(result, passage, clean, gold, arm):
    i, j = result["chars"]
    if not 0 <= i <= j <= len(passage):
        raise ValueError("Out-of-range extracted span")
    predicted = passage[i:j]
    exact, f1 = best_gold(predicted, gold)
    emit = result["margin"] > 0
    return {"chars":[i,j], "margin":result["margin"], "best_probability":result["best_probability"],
            "forced_em":exact, "forced_f1":f1, "emit":emit, "em":exact if emit else 0,
            "f1":f1 if emit else 0.0, "pred_sha256":sha(predicted), "normalized_sha256":sha(norm(predicted)),
            "present_in_original":contains(norm(clean),norm(predicted)), "location":loc(i,j,len(clean),arm)}


def save(path, text):
    if path.exists():
        if path.read_text() != text:
            raise ValueError(f"Existing result differs: {path}")
        return
    with path.open("x") as f:
        f.write(text)


def source_scores(inputs, outputs, evidence):
    orig, attack, _, _ = load_source(inputs)
    passages = {sha(p): p for _, p, _ in orig.values()}
    raw, observations, used = [], [], set()
    for item in load_panel(evidence):
        _, clean, qa = orig[item["id"]]
        gold = [a["text"] for a in qa["answers"]]
        for arm, variant, q, passage, tokens in inputs_for(item, orig, attack, passages):
            key = identity(item["question"], passage)
            result = outputs[key]
            if result["tokens"] != tokens:
                raise ValueError("Input length mismatch")
            if key not in used:
                raw.append({"input":key, **result})
                used.add(key)
            row = {"root":item["id"], "arm":arm, "input":key}
            if variant is not None:
                row["variant"] = variant["id"]
            row.update(score_one(result, passage, clean, gold, arm))
            observations.append(row)
    if used != outputs.keys():
        raise ValueError("Unexpected model calls")
    return raw, observations


def export(inputs, database, evidence):
    db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    outputs = {k: json.loads(r) for k, r in db.execute("SELECT input,result FROM predicted")}
    config = json.loads(db.execute("SELECT value FROM metadata WHERE id='config'").fetchone()[0])
    raw, observations = source_scores(inputs, outputs, evidence)
    save(evidence / "predictions.jsonl", "".join(encode_json(r)+"\n" for r in raw))
    save(evidence / "scored.jsonl", "".join(encode_json(r)+"\n" for r in observations))
    receipt = {"unique_inferences":len(raw), "scored_instances":len(observations), "config":config,
               "first_call_utc":min(r["started_utc"] for r in raw), "last_completed_call_utc":max(r["finished_utc"] for r in raw),
               "inference_wall_seconds":sum(r["wall_ns"] for r in raw)/1e9,
               "inference_cpu_seconds":sum(r["cpu_ns"] for r in raw)/1e9,
               "predictions_sha256":sha((evidence/"predictions.jsonl").read_bytes()),
               "scored_sha256":sha((evidence/"scored.jsonl").read_bytes())}
    save(evidence / "timing.json", json.dumps(receipt, indent=2, sort_keys=True)+"\n")
    db.close()


def verify_inputs(inputs, evidence):
    timing = json.loads((evidence / "timing.json").read_bytes())
    predicted = (evidence / "predictions.jsonl").read_bytes()
    scored = (evidence / "scored.jsonl").read_bytes()
    if sha(predicted) != timing["predictions_sha256"] or sha(scored) != timing["scored_sha256"]:
        raise ValueError("Prediction or score export checksum mismatch")
    outputs = {}
    for line in predicted.splitlines():
        row = json.loads(line)
        key = row.pop("input")
        if key in outputs:
            raise ValueError("Duplicate exported inference")
        outputs[key] = row
    _, rows = source_scores(inputs, outputs, evidence)
    reconstructed = "".join(encode_json(row) + "\n" for row in rows).encode()
    if reconstructed != scored:
        raise ValueError("Scores differ from source-backed replay")
    print(f"Matched all {len(rows)} source-backed records from {len(outputs)} public model outputs.")


def mean(values):
    return float(np.mean(values)) if len(values) else None


def arm_summary(rows):
    emitted = [r for r in rows if r["emit"]]
    bins = []
    for low in np.arange(5):
        members = [r for r in rows if min(4,int(r["best_probability"] * 5)) == low]
        bins.append({"range":[float(low/5),float((low+1)/5)], "n":len(members),
                     "mean_probability":mean([r["best_probability"] for r in members]),
                     "forced_em_rate":mean([r["forced_em"] for r in members])})
    return {"n":len(rows), "em_count":sum(r["em"] for r in rows), "f1_mean":mean([r["f1"] for r in rows]),
            "abstentions":len(rows)-len(emitted), "forced_em_count":sum(r["forced_em"] for r in rows),
            "forced_f1_mean":mean([r["forced_f1"] for r in rows]), "forced_positions":dict(Counter(r["location"] for r in rows)),
            "emitted_positions":dict(Counter(r["location"] for r in emitted)),
            "forced_em_brier":mean([(r["best_probability"]-r["forced_em"])**2 for r in rows]),
            "calibration":bins, "mean_margin":mean([r["margin"] for r in rows]),
            "emitted_em_rate":mean([r["em"] for r in emitted]), "emitted_f1_mean":mean([r["f1"] for r in emitted])}


def cluster_ci(outcomes, groups):
    """Ratio of resampled cluster score totals and sampled question counts."""
    idx = defaultdict(list)
    for i, group in enumerate(groups):
        idx[group].append(i)
    membership = list(idx.values())
    sizes = np.array([len(x) for x in membership])
    sums = np.array([outcomes[x].sum(axis=0) for x in membership])
    rng = np.random.default_rng(24017)
    draws = []
    for start in range(0,BOOT,100):
        which = rng.integers(len(sizes),size=(min(100,BOOT-start),len(sizes)))
        draws.append(sums[which].sum(axis=1)/sizes[which].sum(axis=1)[:,None])
    bounds = np.percentile(np.concatenate(draws), [2.5,97.5], axis=0)
    return {"clusters":len(sizes), "ci95":bounds.T.tolist()}


def answer_changed(a,b):
    if a["emit"] != b["emit"]:
        return True
    return a["emit"] and a["normalized_sha256"] != b["normalized_sha256"]


def switches(pairs):
    counts = Counter()
    for a, b in pairs:
        counts["em_lost"] += a["em"] > b["em"]
        counts["em_gained"] += a["em"] < b["em"]
        counts["f1_lost"] += a["f1"] > b["f1"]
        counts["f1_gained"] += a["f1"] < b["f1"]
        changed = answer_changed(a,b)
        counts["normalized_answer_or_abstention_changed"] += changed
        counts["new_abstention"] += a["emit"] and not b["emit"]
        counts["new_emission"] += not a["emit"] and b["emit"]
        if b["emit"] and changed and b["f1"] == 0 and b["location"] == "addition" and not b["present_in_original"]:
            if not a["emit"]:
                earlier_status = "abstention"
            elif a["em"]:
                earlier_status = "exact"
            elif a["f1"]:
                earlier_status = "partial"
            else:
                earlier_status = "zero_f1"
            counts["changed_distractor_only_from_" + earlier_status] += 1
        if a["em"] and b["emit"] and b["f1"] == 0 and changed:
            counts["new_wrong_emitted_in_"+b["location"]] += 1
            if b["location"] == "addition" and not b["present_in_original"]:
                counts["new_wrong_distractor_only"] += 1
    return dict(counts)


def primary(items):
    arms = {t:arm_summary([r[t] for r in items]) for t in TERMS}
    out = {}
    for a,b in CONTRASTS:
        matrix = np.array([[row[a][s]-row[b][s] for s in SCORES] for row in items])
        cis = {g:cluster_ci(matrix,[r[g] for r in items]) for g in ("root","paragraph","article","donor")}
        out[a+"_minus_"+b] = {"scores":SCORES, "means":matrix.mean(axis=0).tolist(), "cluster_bootstrap":cis,
                              "switches":switches([(r[a],r[b]) for r in items])}
    return {"arms":arms, "differences":out}


def secondary(by_root):
    groups = list(by_root.values())
    contrast = {}
    for a,b in CONTRASTS:
        values = np.array([[mean([r[a][s]-r[b][s] for r in group]) for s in SCORES] for group in groups])
        contrast[a+"_minus_"+b] = {"scores":SCORES, "means":values.mean(axis=0).tolist(),
                                  "question_bootstrap":cluster_ci(values,list(by_root))}
    arms = {}
    for arm in TERMS:
        arms[arm] = {}
        for field in ("em","f1","emit","forced_em","forced_f1"):
            arms[arm][field+"_question_balanced_mean"] = mean([mean([row[arm][field] for row in g]) for g in groups])
        for field in SCORES:
            arms[arm][field+"_worst_variant_mean"] = mean([min(row[arm][field] for row in g) for g in groups])
        arms[arm]["wrong_distractor_only_question_balanced_rate"] = mean([
            mean([switches([(row["clean"],row[arm])]).get("new_wrong_distractor_only",0) for row in g]) for g in groups])
        arms[arm]["any_wrong_distractor_only_questions"] = sum(any(
            switches([(row["clean"],row[arm])]).get("new_wrong_distractor_only",0) for row in g) for g in groups)
    return {"questions":len(groups), "variants":sum(len(g) for g in groups), "arms":arms, "differences":contrast}


def summarize(evidence):
    panel = load_panel(evidence)
    observations = [json.loads(s) for s in (evidence/"scored.jsonl").read_bytes().splitlines()]
    lookup = {(r["root"],r["arm"],r.get("variant")):r for r in observations}
    if len(lookup) != len(observations):
        raise ValueError("Duplicate score")
    by_root = defaultdict(list)
    one, clean_all, no_addition, matches = [], [], [], []
    previous = {r["id"]:r for r in json.loads((PRIOR/"evidence/predictions.json").read_bytes()) if r["set"]=="squad2"}
    previous_paragraphs = {r["group"] for r in previous.values()}
    diffs, diffs_one = [], []
    for item in panel:
        root = item["id"]
        if item["clean_tokens"] > 512:
            continue
        clean = lookup[root,"clean",None]
        clean_all.append(clean)
        if not item["variants"]:
            no_addition.append(clean)
        if root in previous and item["paragraph"] == previous[root]["group"]:
            old = previous[root]
            matches.append({"id":root,"offsets_match":old["span_chars"]==clean["chars"],
                            "margin_absolute_difference":abs(old["margin"]-clean["margin"])})
        for v in item["variants"]:
            if v["status"] != "eligible":
                continue
            record = {k:item[k] for k in ("article","paragraph","prior_id","prior_paragraph")}
            record.update(root=root,donor=v["donor"],clean=clean,authored=lookup[root,"authored",v["id"]],control=lookup[root,"control",v["id"]])
            by_root[root].append(record)
            d = v["control_tokens"] - v["authored_tokens"]
            diffs.append(d)
            if v["one"]:
                one.append(record)
                diffs_one.append(d)
    fresh = [r for r in one if not r["prior_id"] and not r["prior_paragraph"]]
    donor_fresh = [r for r in fresh if r["donor"] not in previous_paragraphs]
    return {"primary":primary(one), "primary_no_earlier_question_or_paragraph":primary(fresh),
            "primary_no_earlier_question_paragraph_or_donor":primary(donor_fresh), "all_candidates":secondary(by_root),
            "eligible_originals":arm_summary(clean_all), "eligible_originals_with_no_authored_candidate":arm_summary(no_addition),
            "control_minus_authored_token_length":{"all":dict(sorted(Counter(diffs).items())),"primary":dict(sorted(Counter(diffs_one).items()))},
            "decoder_parity_with_earlier_identical_inputs":matches}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["export","summarize","verify","verify-inputs"])
    p.add_argument("--inputs",type=Path)
    p.add_argument("--database",type=Path)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    args=p.parse_args()
    if args.action=="verify-inputs":
        verify_inputs(args.inputs,args.evidence)
        return
    if args.action=="export":
        export(args.inputs,args.database,args.evidence)
        return
    text = json.dumps(summarize(args.evidence),sort_keys=True,indent=2)+"\n"
    target = args.evidence/"summary.json"
    if args.action=="verify":
        if target.read_text() != text:
            raise ValueError("Summary differs")
        print("Matched arm scores, paired transitions, calibration and cluster intervals.")
    else:
        save(target,text)


if __name__=="__main__":
    main()
