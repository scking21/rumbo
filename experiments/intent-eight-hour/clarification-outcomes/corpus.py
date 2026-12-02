"""Pinned ClariQ inputs and the structural matched-topic sampling frame."""

from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import pickle
import urllib.request

import numpy as np

ROOT = Path(__file__).resolve().parent
REV = "46885a544581a0af8aff0681d29e4971807e2912"
BASE = f"https://raw.githubusercontent.com/aliannejadi/ClariQ/{REV}/data/"
DIGESTS = {
    "train.tsv":"65d3da13b2d6ea77e7eaa45290894ffc162a5bd000e7640decd1b0a272a6e9d1",
    "dev.tsv":"68d2a5f87eab73721979b5f45f64099a9b2f080db1d0ce4b979d9daa4249906e",
    "test.tsv":"58f83a6fb1f50a2ccf7cb52e37b4a5b335ddd5905ddb80fc219b436513b85c85",
    "question_bank.tsv":"266f501bdc31afbc8a763685ea0de82949137a2779241b325f5ee03026f42f1b",
    "single_turn_train_eval.pkl":"afb354194e7a16e09990f9c535a2a9a0c650e7ff79bf8ab0c305f81f0e59bebf",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def get(cache,name):
    path=cache/name
    if path.exists():
        raw=path.read_bytes()
    else:
        with urllib.request.urlopen(BASE+name,timeout=90) as response:
            raw=response.read()
    if sha(raw)!=DIGESTS[name]:
        raise ValueError(f"Input digest mismatch for {name}")
    if not path.exists():
        cache.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw)
    return raw


def tsv(cache,name):
    return list(csv.DictReader(io.StringIO(get(cache,name).decode("utf-8-sig"),newline=""),delimiter="\t"))


def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n")


def normalize(text):
    return " ".join(text.casefold().split())


def exclusions(cache):
    prior=ROOT.parent/"external/results/predictions.json"
    qulac=ROOT.parents[1]/"intent-twenty/extension/public-clarifications/cases.json"
    if sha(prior.read_bytes())!="8140bcb0ed814de7ca08e408a17253a1625c0fc1db7bd1da4780616eb0660105":
        raise ValueError("ClariQ exclusion artifact changed")
    if sha(qulac.read_bytes())!="9d00f740622c3a39843f051a7f6f1dbc7fd03055c460e62599711cb6c1892b24":
        raise ValueError("Qulac exclusion artifact changed")
    previous={int(r["topic_id"]) for r in json.loads(prior.read_text())}
    other={int(r["topic_id"]) for r in json.loads(qulac.read_text())}
    if previous!={int(r["topic_id"]) for r in tsv(cache,"test.tsv")} or len(other)!=16:
        raise ValueError("Unexpected prior topic set")
    return previous,other


def bank(cache):
    result={}
    for r in tsv(cache,"question_bank.tsv"):
        qid=r["question_id"]
        q=r["question"].strip()
        if qid in result and normalize(q)!=normalize(result[qid]):
            raise ValueError("Inconsistent question bank")
        result[qid]=q
    return result


def frame(cache,name,questions):
    prior,other=exclusions(cache)
    rows=tsv(cache,name+".tsv")
    all_topics={int(r["topic_id"]) for r in rows}
    grouped=defaultdict(list)
    train_reuse=defaultdict(set)
    for r in rows:
        tid=int(r["topic_id"])
        if tid in prior or tid in other:
            continue
        grouped[tid].append(r)
        if r["answer"].strip() and r["question_id"]!="Q00001" and questions.get(r["question_id"]):
            train_reuse[r["question_id"]].add(tid)
    topics={}
    reasons=Counter()
    for tid,items in sorted(grouped.items()):
        inputs={r["initial_request"].strip() for r in items}
        if len(inputs)!=1:
            raise ValueError(f"More than one original request in {name} topic {tid}")
        cells=defaultdict(lambda:defaultdict(set))
        for r in items:
            f,q,answer=r["facet_id"].strip(),r["question_id"].strip(),normalize(r["answer"])
            if f and q!="Q00001" and questions.get(q) and answer:
                cells[f][q].add(answer)
        if len(cells)<2:
            reasons["fewer_than_two_answered_facets"]+=1
            continue
        possible=set.intersection(*({qid for qid,vals in by_q.items() if len(vals)==1} for by_q in cells.values()))
        if len(possible)<2:
            reasons["fewer_than_two_questions_shared_across_all_facets"]+=1
            continue
        topics[tid]={"request":inputs.pop(),"facets":sorted(cells),"candidates":sorted(possible)}
    return topics,train_reuse,{"source_topics":len(all_topics),"excluded_prior_clariq":sorted(all_topics&prior),
                                "excluded_prior_qulac":sorted(all_topics&other),"retained_before_structure":len(grouped),
                                "excluded_structure":dict(reasons),"matched_topics":len(topics),
                                "matched_facets":sum(len(r["facets"]) for r in topics.values())}


class OfficialNumbers(pickle.Unpickler):
    def find_class(self,module,name):
        if (module,name)==("numpy","dtype"):
            return np.dtype
        if (module,name)==("numpy.core.multiarray","scalar"):
            return np._core.multiarray.scalar
        raise ValueError(f"Unexpected pickle global {module}.{name}")


def score_slice(cache,allowed_facets):
    # The authors distribute one pickle for both splits. Only explicitly requested
    # facet entries leave this function; model fitting passes training facets alone.
    source=OfficialNumbers(io.BytesIO(get(cache,"single_turn_train_eval.pkl"))).load()
    metric=source["NDCG3"]
    return {f:metric[f] for f in sorted(allowed_facets) if f in metric}


def value(db,facet,question,arm):
    row=db.get(facet,{}).get(question,{})
    score=row.get(arm)
    if score is None or not np.isfinite(float(score)):
        return None
    score=float(score)
    if not 0 <= score <= 1.000001:
        raise ValueError("Non-normalized reported retrieval score")
    return score
