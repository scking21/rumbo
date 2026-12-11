"""Evaluate distinct same-article CANARD source assignments on unused test conversations."""

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np
from scipy.stats import binomtest

COMPANION = Path(__file__).resolve().parent.parent / "external" / "canard"
sys.path.insert(0, str(COMPANION))
from evaluate import digest, features, get_rows, key, norm, write_json
from semantic import semantic_features

EXCLUSION_SHA = "7851a326e7da6548cd26eba2e3a1327175228c43b78b2871ac3b8e04931e1b39"
FRAMES = ("exact_across", "exact_within", "similar_across")
METHODS = ("article", "question", "question_article", "recent", "user", "answer", "full", "full_section", "swapped")


def group_rows(rows, fn):
    groups = defaultdict(list)
    for row in rows:
        groups[fn(row)].append(row)
    return groups


def prepare(test, exclusion):
    data = exclusion.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXCLUSION_SHA:
        raise ValueError("Wrong earlier case set")
    previous = {r["target"].rsplit(":", 1)[0] for r in json.loads(data)}
    if len(previous) != 392 or not previous <= {r["QuAC_dialog_id"] for r in test}:
        raise ValueError("Earlier conversation IDs do not match the pinned test split")
    fresh = [r for r in test if r["QuAC_dialog_id"] not in previous]
    rows = [r for r in fresh if r["Question_no"] > 1 and norm(r["Question"]) and norm(r["Rewrite"])]
    by_title = group_rows(rows, lambda r: norm(r["History"][0]))
    counts = {
        "raw_test_turns": len(test), "raw_test_dialogues": len({r["QuAC_dialog_id"] for r in test}),
        "excluded_dialogues": len(previous), "excluded_turns": len(test)-len(fresh),
        "remaining_dialogues": len({r["QuAC_dialog_id"] for r in fresh}), "remaining_turns": len(fresh),
        "nonempty_turns_with_history": len(rows), "eligible_dialogues_with_history": len({r["QuAC_dialog_id"] for r in rows}),
        "article_groups": len(by_title), "articles_with_multiple_fresh_dialogues": sum(
            len({r["QuAC_dialog_id"] for r in v}) > 1 for v in by_title.values()),
    }
    return by_title, counts


def enumerate_edges(by_title):
    buckets = {name: [] for name in FRAMES}
    for group in by_title.values():
        current = {key(r): norm(r["Question"]) for r in group}
        rewrites = {key(r): norm(r["Rewrite"]) for r in group}
        words = {s: set(s.split()) for s in current.values()}
        for a, b in combinations(group, 2):
            a, b = sorted((a,b), key=key)
            ak, bk = key(a), key(b)
            if rewrites[ak] == rewrites[bk]:
                continue
            qa, qb = current[ak], current[bk]
            within = a["QuAC_dialog_id"] == b["QuAC_dialog_id"]
            pair = f"{ak}|{bk}"
            hash_order = digest("CANARD-hard-edge-20261202|" + pair)
            same_section = norm(a["History"][1]) == norm(b["History"][1])
            jaccard = sequence = 1.0
            if qa == qb:
                frame = "exact_within" if within else "exact_across"
                order = (hash_order,) if within else (not same_section, hash_order)
            else:
                if within:
                    continue
                jaccard = len(words[qa] & words[qb]) / len(words[qa] | words[qb])
                if jaccard < .50:
                    continue
                sequence = SequenceMatcher(None, qa, qb, autojunk=False).ratio()
                if sequence < .60:
                    continue
                frame = "similar_across"
                order = (not same_section, -jaccard, -sequence, hash_order)
            buckets[frame].append({
                "order": order, "key": pair, "a": a, "b": b, "same_section": same_section,
                "jaccard": jaccard, "sequence": sequence,
                "dialogues": frozenset((a["QuAC_dialog_id"], b["QuAC_dialog_id"])),
            })
    return buckets


def stats(edges):
    return {"edges": len(edges), "dialogues": len({d for e in edges for d in e["dialogues"]}),
            "same_section_edges": sum(e["same_section"] for e in edges),
            "cross_section_edges": sum(not e["same_section"] for e in edges)}


def match(buckets):
    used, picked, selection = set(), {}, {}
    for name in FRAMES:
        edges = buckets[name]
        available = [e for e in edges if used.isdisjoint(e["dialogues"])]
        chosen = []
        for e in sorted(available, key=lambda e: (e["order"], e["key"])):
            if used.isdisjoint(e["dialogues"]):
                chosen.append(e)
                used.update(e["dialogues"])
        picked[name] = chosen
        selection[name] = {"before_earlier_frames": stats(edges), "after_earlier_frames": stats(available),
                           "selected": stats(chosen), "decisions": len(chosen)*2}
    return picked, selection


def decide(row, other, option, sim):
    h, donor = row["History"], other["History"]
    question = sim(norm(row["Question"]),option)
    title = sim(h[0],option)
    base = question + .5 * title
    u, a = (max(sim(s,option) for s in h[start::2]) for start in (2,3))
    su, sa = (max(sim(s,option) for s in donor[start::2]) for start in (2,3))
    full = base + .5*(u+a)
    return {
        "article": title, "question": question, "question_article": base,
        "recent": base + .5*(sim(h[-2],option) + sim(h[-1],option)),
        "user": base+.5*u, "answer": base+.5*a, "full": full,
        "full_section": full+.5*sim(h[1],option), "swapped": base+.5*(su+sa),
    }


def cases_by_model(edges, sim):
    out = []
    for e in edges:
        a, b = e["a"], e["b"]
        options = sorted((a,b), key=lambda r: digest("CANARD-hard-option-20261202|" + key(r)))
        for row, donor in ((a,b),(b,a)):
            gold = [key(r) for r in options].index(key(row))
            values = [decide(row,donor,r["Rewrite"],sim) for r in options]
            correct, margins = {}, {}
            for m in METHODS:
                delta = values[1][m] - values[0][m]
                correct[m] = int(int(delta > 1e-12) == gold)
                margins[m] = round(delta if gold else -delta,10)
            out.append({"pair":e["key"], "target":key(row), "donor":key(donor),
                        "article_sha256":digest(norm(row["History"][0])),
                        "current_question_sha256":digest(norm(row["Question"])),
                        "same_section":e["same_section"], "jaccard":round(e["jaccard"],10),
                        "sequence_ratio":round(e["sequence"],10),
                        "margins":margins, "correct":correct})
    return out


def outcomes(cases):
    groups = group_rows(cases, lambda r:r["pair"])
    if not groups:
        return {"pairs":0,"decisions":0,"full_minus_answer":None,"methods":{}}
    if any(len(v)!=2 for v in groups.values()):
        raise ValueError("Expected exactly two source choices in each pair")
    models = {}
    for m in METHODS:
        totals = Counter(sum(r["correct"][m] for r in v) for v in groups.values())
        models[m] = {"correct":sum(r["correct"][m] for r in cases),
                     "both":totals[2],"one":totals[1],"neither":totals[0]}
    changes = [r["correct"]["full"]-r["correct"]["answer"] for r in cases]
    values = np.array([sum(r["correct"]["full"]-r["correct"]["answer"] for r in v)/2
                       for v in groups.values()])
    rng = np.random.default_rng(813626)
    boot = rng.choice(values,size=(10000,len(values)),replace=True).mean(axis=1)
    improved, declined = int(sum(values>0)), int(sum(values<0))
    return {"pairs":len(groups),"decisions":len(cases),"methods":models,
            "full_minus_answer":{
                "difference":float(values.mean()),"discordant_gains":changes.count(1),"discordant_losses":changes.count(-1),
                "positive_pairs":improved,"negative_pairs":declined,"tied_pairs":int(sum(values==0)),
                "paired_bootstrap_95":np.quantile(boot,[.025,.975]).tolist(),
                "sign_test_two_sided":float(binomtest(improved,improved+declined).pvalue) if improved+declined else 1.0,
            }}


def main(cache, exclusion, out):
    train, test = get_rows(cache)
    raw, population = prepare(test,exclusion)
    groups, selection = match(enumerate_edges(raw))
    all_pairs = [(edge["key"],edge["a"],edge["b"]) for g in groups.values() for edge in g]
    summary = {"population":population,"selection":selection,"models":{}}
    out.mkdir(parents=True,exist_ok=True)
    write_json(out/"frame.json",{"population":population,"selection":selection})
    print(json.dumps(selection),flush=True)
    for name in ("semantic","lexical"):
        if all_pairs:
            sim = semantic_features(cache,all_pairs) if name=="semantic" else features(train,test,all_pairs)[0]
        result, scored = {}, {}
        for frame, edges in groups.items():
            rows = cases_by_model(edges,sim) if edges else []
            result[frame] = outcomes(rows)
            scored[frame] = rows
        summary["models"][name] = result
        write_json(out/f"{name}-cases.json",scored)
    write_json(out/"summary.json",summary)
    print(json.dumps({model:{f:(v["pairs"],v["methods"].get("full",{}).get("correct")) for f,v in frames.items()}
                      for model,frames in summary["models"].items()}))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--exclusion",type=Path,default=COMPANION/"results/cases.json")
    a=p.parse_args()
    main(a.cache,a.exclusion,a.out)
