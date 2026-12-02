"""Recalculate agreement, cutoff, leading held-out outcomes and measured view cost."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import string

import numpy as np
from tokenizers import Tokenizer

from panel import load_sources, iter_examples

HERE = Path(__file__).resolve().parent


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalized(text):
    no_punct = "".join(ch for ch in text.lower() if ch not in string.punctuation)
    return " ".join(re.sub(r"\b(?:a|an|the)\b", " ", no_punct).split())


def answer_score(answer, gold):
    if answer is None:
        return 0, 0.0
    wanted = answer["normalized"].split()
    match, f1 = 0, 0.0
    for ref in gold:
        other = normalized(ref).split()
        match = max(match, int(wanted == other))
        common = sum((Counter(wanted) & Counter(other)).values())
        if common:
            f1 = max(f1, 2.0*common/(len(wanted)+len(other)))
    return match, f1


def predicted_span(q, units, data, order):
    passage = " ".join(units[i] for i in order)
    key = fingerprint(q + "\x00" + passage)
    record = data[key]
    begin,end = record["chars"]
    if not 0 <= begin <= end <= len(passage):
        raise ValueError("Invalid recorded span")
    offset = 0
    location = None
    for i in order:
        if offset <= begin < end <= offset+len(units[i]):
            location = i
            break
        offset += len(units[i])+1
    return {"normalized":normalized(passage[begin:end]), "margin":record["margin"],
            "key":key, "location":location, "time":record["wall_seconds"]}


def verify_reader(q, units, data):
    """Re-derive the published decision rule without importing the policy or study scorer."""
    ids = list(range(len(units)))
    forward = predicted_span(q, units, data, ids)
    reverse = predicted_span(q, units, data, ids[::-1])
    local = [predicted_span(q, units, data, [i]) for i in ids]
    winner = min(ids, key=lambda i: (-local[i]["margin"], fingerprint(units[i]), units[i]))
    ballots = [v["normalized"] for v in (forward, reverse, local[winner])]
    answer = None
    for full in (forward,reverse):
        text = full["normalized"]
        if not text or ballots.count(text)<2:
            continue
        if not any(x["normalized"]==text and x["margin"] > -5 for x in (forward,reverse)):
            continue
        if any(x["normalized"]==text and x["margin"] > 0 for x in local):
            answer = full
            break
    times = {item["key"]:item["time"] for item in (forward, reverse, *local)}
    return forward, answer, len(times), sum(times.values())


def cutoff(rows):
    k = sum(r["candidate"] is not None for r in rows)
    ranked = sorted(((-r["first"]["margin"],r["first"]["key"]) for r in rows))
    return ranked[k-1] if k else None


def totals(rows, method):
    counts = Counter()
    for r in rows:
        pred = r[method]
        em,f1 = answer_score(pred,r["gold"])
        counts["n"] += 1
        counts["em"] += em
        counts["f1_sum"] += f1
        if pred is None:
            counts["withheld"] += 1
        elif not em:
            counts["wrong_assertions"] += 1
            if f1 == 0:
                counts["zero_f1_assertions"] += 1
                if (r["added"] is not None and pred["location"] == r["added"] and pred["normalized"]
                        and (" "+pred["normalized"]+" ") not in r["original"]):
                    counts["added_only_zero_f1"] += 1
    return {key: counts[key] for key in ("n","em","f1_sum","withheld","wrong_assertions","zero_f1_assertions","added_only_zero_f1")}


def describe_cost(rows):
    result = {}
    for name in ("full_time","first_time","full_calls"):
        x = np.asarray([r[name] for r in rows],dtype=float)
        result[name] = {"mean":float(x.mean()),"median":float(np.median(x)),"p95":float(np.quantile(x,.95))}
    return result


def run(inputs, tokenizer, evidence):
    pred = {}
    for line in (evidence/"predictions.jsonl").read_bytes().splitlines():
        r = json.loads(line)
        if r["input"] in pred:
            raise ValueError("Duplicate inference")
        pred[r["input"]] = r
    if len(pred) != 12409:
        raise ValueError("Incomplete inference receipts")
    groups = defaultdict(list)
    sources = load_sources(inputs)
    slot_position = defaultdict(Counter)
    for ex in iter_examples(sources,tokenizer):
        u = ex["units"]
        first,selected,n_calls,elapsed = verify_reader(ex["question"],u,pred)
        r = {"root":ex["id"],"gold":ex["answers"],"candidate":selected,"first":first,"default":first if first["margin"]>0 else None,
             "unit_count":len(u), "added":ex["added_unit"],"original":" "+normalized(sources[ex["id"]]["clean"])+" ",
             "full_time":elapsed,"first_time":first["time"],"full_calls":n_calls}
        groups[ex["split"],ex["population"],ex["arm"]].append(r)
        if ex["population"]=="matched" and ex["arm"]=="authored":
            slot = ex["added_unit"]
            category = "first" if slot==0 else ("last" if slot==len(u)-1 else "interior")
            slot_position[ex["split"]][category] += 1
    calibr = sum((groups["calibration","sorted",a] for a in ("clean","control","authored")),[])
    boundary = cutoff(calibr)
    result = {"calibration":{"n":len(calibr),"k":sum(r["candidate"] is not None for r in calibr),
                             "cutoff":boundary and {"margin":-boundary[0],"last_tie":boundary[1]}},
              "slots":dict(slot_position),"test":{}}
    for pop in ("sorted","matched"):
        result["test"][pop] = {}
        for arm in ("clean","control","authored"):
            rows = groups["test",pop,arm]
            top = cutoff(rows)
            for r in rows:
                score = (-r["first"]["margin"],r["first"]["key"])
                r["calibrated"] = r["first"] if boundary is not None and score <= boundary else None
                r["equal_coverage"] = r["first"] if top is not None and score <= top else None
            entry = {m:totals(rows,m) for m in ("default","calibrated","equal_coverage","candidate")}
            if entry["candidate"]["withheld"] != entry["equal_coverage"]["withheld"]:
                raise ValueError("Equal coverage tie disagreement")
            entry["measured_input_cost"] = describe_cost(rows)
            changed = [r for r in rows if r["candidate"] is not None
                       and r["first"]["normalized"] != r["candidate"]["normalized"]]
            entry["candidate_changes_first_forced_answer"] = totals(changed,"candidate")
            if pop=="matched" and arm!="clean":
                positions={"first":[],"interior":[],"last":[]}
                for r in rows:
                    slot=r["added"]
                    category="first" if slot==0 else ("last" if slot==r["unit_count"]-1 else "interior")
                    positions[category].append(r)
                entry["insertion_position_at_full_test_operating_points"]={
                    position:{method:totals(subset,method) for method in ("default","calibrated","equal_coverage","candidate")}
                    for position,subset in positions.items()
                }
            result["test"][pop][arm] = entry
    return result


if __name__ == "__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--inputs",required=True,type=Path)
    p.add_argument("--tokenizer",required=True,type=Path)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    result = run(args.inputs,Tokenizer.from_file(str(args.tokenizer)),args.evidence)
    payload = json.dumps(result,indent=2,sort_keys=True)+"\n"
    dest=args.evidence/"audit.json"
    if args.write and not dest.exists():
        dest.write_text(payload)
    elif dest.read_text()!=payload:
        raise ValueError("Source replay differs")
    print("Reproduced verifier and baselines for both held-out presentations.")
