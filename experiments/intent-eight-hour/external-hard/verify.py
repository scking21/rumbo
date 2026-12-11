"""Independently enumerate aligned pairs and check all case IDs, choices and aggregate counts."""

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import combinations, product
import json
import re
from pathlib import Path
import zipfile


def norm(s):
    return tuple(re.findall(r"[^\W_]+",s.replace("’","'").casefold()))


def token_id(r):
    return r["QuAC_dialog_id"] + ":" + str(r["Question_no"])


def run(cache, exclusion, results):
    archive = cache / "CANARD_Release.zip"
    assert sha256(archive.read_bytes()).hexdigest() == "ec5fa4c580b5b3759401d691d6035fdc5caf5c481d4a735410e86b8664288110"
    assert sha256(exclusion.read_bytes()).hexdigest() == "7851a326e7da6548cd26eba2e3a1327175228c43b78b2871ac3b8e04931e1b39"
    with zipfile.ZipFile(archive) as z:
        all_rows = json.loads(z.read("CANARD_Release/test.json"))
    excluded = {r["target"].rsplit(":",1)[0] for r in json.loads(exclusion.read_bytes())}
    dialogs = defaultdict(dict)
    rows = {}
    for r in all_rows:
        if r["QuAC_dialog_id"] in excluded or r["Question_no"]<=1 or not norm(r["Question"]) or not norm(r["Rewrite"]):
            continue
        k = token_id(r)
        rows[k] = r
        dialogs[norm(r["History"][0])].setdefault(r["QuAC_dialog_id"],[]).append(k)

    edges = defaultdict(list)
    counts = Counter()
    for article in dialogs.values():
        # Enumerate by combinations of conversations first, independently of the production turn-first enumeration.
        for d1, d2 in combinations(article.keys(),2):
            for left, right in product(article[d1],article[d2]):
                x,y = sorted((left,right))
                qa,qb = (norm(rows[k]["Question"]) for k in (x,y))
                counts["same_article_across_turn_pairs_before_question_filter"] += 1
                if qa == qb:
                    counts["exact_across_before_distinct_rewrite"] += 1
                    tag,j,ratio="exact_across",1.0,1.0
                else:
                    j=len(set(qa)&set(qb))/len(set(qa)|set(qb))
                    if j < .5:
                        continue
                    ratio=SequenceMatcher(None," ".join(qa)," ".join(qb),autojunk=False).ratio()
                    if ratio < .6:
                        continue
                    counts["similar_across_before_distinct_rewrite"] += 1
                    tag="similar_across"
                if norm(rows[x]["Rewrite"]) != norm(rows[y]["Rewrite"]):
                    edges[tag].append((x,y,j,ratio))
        for keys in article.values():
            for left, right in combinations(keys,2):
                counts["within_dialogue_turn_pairs_before_question_filter"] += 1
                x,y=sorted((left,right))
                if norm(rows[x]["Question"]) == norm(rows[y]["Question"]):
                    counts["exact_within_before_distinct_rewrite"] += 1
                    if norm(rows[x]["Rewrite"]) != norm(rows[y]["Rewrite"]):
                        edges["exact_within"].append((x,y,1.0,1.0))

    report=json.loads((results/"summary.json").read_text())
    used=set()
    per_model={m:json.loads((results/(m+"-cases.json")).read_text()) for m in report["models"]}
    for frame, numbers in report["selection"].items():
        assert len(edges[frame]) == numbers["before_earlier_frames"]["edges"]
        candidates=[]
        for x,y,j,r in edges[frame]:
            identifiers={rows[x]["QuAC_dialog_id"],rows[y]["QuAC_dialog_id"]}
            if not identifiers.isdisjoint(used):
                continue
            pair=x+"|"+y
            digest=sha256(("CANARD-hard-edge-20261202|"+pair).encode()).hexdigest()
            mismatch=norm(rows[x]["History"][1]) != norm(rows[y]["History"][1])
            order=(digest,) if frame=="exact_within" else (mismatch,-j,-r,digest)
            candidates.append((order,pair,identifiers))
        assert len(candidates)==numbers["after_earlier_frames"]["edges"]
        chosen=[]
        for _,pair,identifiers in sorted(candidates):
            if used.isdisjoint(identifiers):
                chosen.append(pair)
                used.update(identifiers)
        for model,frames in per_model.items():
            cases=frames[frame]
            assert Counter(r["pair"] for r in cases)=={p:2 for p in chosen}
            metrics=report["models"][model][frame]
            assert len(cases)==metrics["decisions"]==2*metrics["pairs"]
            for r in cases:
                target,donor=r["target"],r["donor"]
                assert {target,donor}==set(r["pair"].split("|"))
                # The selected hard pairs have identical raw article titles as well as normalized titles.
                assert rows[target]["History"][0]==rows[donor]["History"][0]
                first=min((target,donor),key=lambda k:sha256(("CANARD-hard-option-20261202|"+k).encode()).hexdigest())
                for method,margin in r["margins"].items():
                    assert r["correct"][method]==int(margin>0 if abs(margin)>1e-10 else target==first)
            for method,score in metrics["methods"].items():
                assert sum(row["correct"][method] for row in cases)==score["correct"]
                assert score["both"]+score["one"]+score["neither"]==len(chosen)
                assert 2*score["both"]+score["one"]==score["correct"]
    assert not used & excluded
    counts["unique_selected_dialogues"]=len(used)
    for name in ("exact_across_before_distinct_rewrite", "exact_within_before_distinct_rewrite",
                 "similar_across_before_distinct_rewrite"):
        counts.setdefault(name,0)
    return dict(sorted(counts.items()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--results",type=Path,required=True)
    p.add_argument("--exclusion",type=Path,default=Path(__file__).resolve().parent.parent/"external/canard/results/cases.json")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    audit=run(a.cache,a.exclusion,a.results)
    text=json.dumps(audit,indent=2)+"\n"
    if a.out:
        a.out.write_text(text)
    print(text,end="")
