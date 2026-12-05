"""Compare sealed choices using official ClariQ per-facet document-retrieval outcomes."""

import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import re

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from corpus import bank,frame,normalize,score_slice,sha,tsv,value,write

CHOICES_SHA="3fa3677e826c6c237d31b543b65c826f79a96400dc599c2725cbc083e35742ae"
POLICIES=("no_question","learned_answer","learned_no_answer","bm25_answer","bm25_no_answer",
          "generic_answer","generic_no_answer","stopping","facet_oracle")


def compare(by_topic,left,right):
    delta=np.array([r[left]-r[right] for r in by_topic.values()])
    rng=np.random.default_rng(372291)
    boot=rng.choice(delta,size=(10000,len(delta)),replace=True).mean(axis=1)
    return {"mean_difference":float(delta.mean()),
            "paired_topic_bootstrap_95":np.quantile(boot,[.025,.975]).tolist(),
            "topic_gains":int(np.sum(delta>1e-12)),"topic_losses":int(np.sum(delta< -1e-12)),
            "topic_ties":int(np.sum(abs(delta)<=1e-12))}


def wordset(text):
    return set(re.findall(r"[^\W_]+",text.casefold()))-ENGLISH_STOP_WORDS


def overlap_data(rows):
    descriptions=defaultdict(set)
    answers=defaultdict(set)
    for r in rows:
        t,f,q=int(r["topic_id"]),r["facet_id"],r["question_id"]
        if r["facet_desc"].strip():
            descriptions[t,f].add(normalize(r["facet_desc"]))
        if r["answer"].strip():
            answers[t,f,q].add(normalize(r["answer"]))
    return descriptions,answers


def main(cache,choices_file,out):
    if sha(choices_file.read_bytes())!=CHOICES_SHA:
        raise ValueError("Unrecognized frozen decision file")
    choices=json.loads(choices_file.read_text())
    questions=bank(cache)
    original,_,_=frame(cache,"dev",questions)
    if {r["topic_id"] for r in choices}!=set(original):
        raise ValueError("Missing structurally eligible decision")
    gold=score_slice(cache,{f for r in choices for f in r["facets"]})
    descriptions,answers=overlap_data(tsv(cache,"dev.tsv"))
    outcomes=[]
    missing={}
    overlaps=Counter()
    by_topic={}
    selections=Counter()
    for choice in choices:
        t=choice["topic_id"]
        selectors=choice["selectors"]
        if any(q not in original[t]["candidates"] for q in selectors.values()) or choice["facets"]!=original[t]["facets"]:
            raise ValueError("Choice and source frame disagree")
        cells=[]
        gaps=[]
        for f in choice["facets"]:
            row={"no_question":value(gold,f,"Q00001","with_answer")}
            for selector,q in selectors.items():
                row[selector+"_answer"]=value(gold,f,q,"with_answer")
                row[selector+"_no_answer"]=value(gold,f,q,"no_answer")
            if any(x is None for x in row.values()):
                gaps.append({"facet":f,"absent_actual_scores":[k for k,v in row.items() if v is None]})
                continue
            oracle=[value(gold,f,q,"with_answer") for q in choice["candidates"]]
            row["facet_oracle"]=max(v for v in oracle if v is not None)
            row["stopping"]=row["learned_answer"] if choice["asked_if_positive"] else row["no_question"]
            cells.append({"topic_id":t,"facet_id":f,"scores":row})
        if gaps:
            missing[str(t)]=gaps
            continue
        selected=selectors["learned"]
        for c in cells:
            f=c["facet_id"]
            d=descriptions[t,f]
            a=answers[t,f,selected]
            if len(a)!=1 or len(d)!=1:
                c["residual_facet_words_in_answer"]="source descriptions/answers not unique"
                overlaps["unavailable"]+=1
                continue
            residual=wordset(next(iter(d)))-wordset(original[t]["request"])-wordset(questions[selected])
            if not residual:
                c["residual_facet_words_in_answer"]=None
                overlaps["no_residual_words"]+=1
            else:
                included=len(residual&wordset(next(iter(a))))
                c["residual_facet_words_in_answer"]={"residual":len(residual),"in_reply":included}
                overlaps["eligible"]+=1
                overlaps["at_least_half"]+=included*2>=len(residual)
        outcomes.extend(cells)
        by_topic[t]={k:sum(c["scores"][k] for c in cells)/len(cells) for k in POLICIES}
        selections["learned_equals_generic"]+=selectors["learned"]==selectors["generic"]
        selections["learned_equals_bm25"]+=selectors["learned"]==selectors["bm25"]
        selections["generic_equals_bm25"]+=selectors["generic"]==selectors["bm25"]
        selections["stopping_asked"]+=choice["asked_if_positive"]
    if not outcomes:
        raise ValueError("No matched official evaluation outcomes")
    result={
        "choices_sha256":CHOICES_SHA,"structural_topics":len(choices),"matched_topics":len(by_topic),
        "matched_facets":len(outcomes),"topics_with_missing_official_scores":missing,
        "equal_topic_mean":{k:float(np.mean([c[k] for c in by_topic.values()])) for k in POLICIES},
        "equal_facet_mean":{k:float(np.mean([c["scores"][k] for c in outcomes])) for k in POLICIES},
        "paired_comparisons":{},"selector_agreement":dict(selections),"answer_overlap":dict(overlaps),
    }
    for left,right in [("learned_answer","generic_answer"),("learned_answer","bm25_answer"),
                       ("learned_answer","no_question"),("learned_answer","learned_no_answer"),
                       ("stopping","no_question"),("bm25_answer","no_question"),("generic_answer","no_question"),
                       ("generic_answer","generic_no_answer"),("bm25_answer","bm25_no_answer")]:
        result["paired_comparisons"][left+"_minus_"+right]=compare(by_topic,left,right)
    write(out/"facet-scores.json",outcomes)
    write(out/"summary.json",result)
    print("Scored",len(by_topic),"topics and",len(outcomes),"facets. Primary",
          result["paired_comparisons"]["learned_answer_minus_generic_answer"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--choices",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.cache,a.choices,a.out)
