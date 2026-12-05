"""Fit on official training topics and freeze all held-out questions before retrieval scoring."""

import argparse
from collections import Counter
import math
from pathlib import Path
import re
import sys

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS,TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from corpus import ROOT,bank,frame,score_slice,sha,value,write

sys.path.insert(0,str(ROOT.parent/"external"))
from predict import sentence_vectors


def tokens(text):
    return [w for w in re.findall(r"[^\W_]+",text.casefold()) if w not in ENGLISH_STOP_WORDS]


class BM25:
    def __init__(self,questions):
        docs=[tokens(q) for q in sorted(set(questions.values())-{""})]
        df=Counter(w for d in docs for w in set(d))
        self.idf={w:math.log(1+(len(docs)-n+.5)/(n+.5)) for w,n in df.items()}
        self.mean=sum(map(len,docs))/len(docs)

    def score(self,query,question):
        counts=Counter(question)
        norm=1.2*(.25+.75*len(question)/self.mean)
        return sum(self.idf.get(w,0)*2.2*counts[w]/(counts[w]+norm) for w in query)


def main(cache,out):
    questions=bank(cache)
    train,reuse,train_frame=frame(cache,"train",questions)
    test,_,test_frame=frame(cache,"dev",questions)
    train_facets={f for t in train.values() for f in t["facets"]}
    test_facets={f for t in test.values() for f in t["facets"]}
    if train.keys()&test.keys() or train_facets&test_facets:
        raise ValueError("Train and held-out retrieval unit overlap")
    scores=score_slice(cache,train_facets)
    labels={}
    for tid,topic in train.items():
        for q in topic["candidates"]:
            diffs=[]
            for f in topic["facets"]:
                true=value(scores,f,q,"with_answer")
                stop=value(scores,f,"Q00001","with_answer")
                if true is None or stop is None:
                    break
                diffs.append(true-stop)
            if len(diffs)==len(topic["facets"]):
                labels[tid,q]=float(np.mean(diffs))
    if not labels:
        raise ValueError("No complete official training targets")
    generic=min(reuse,key=lambda q:(-len(reuse[q]),q))
    documents={questions[generic]}
    for topic in [*train.values(),*test.values()]:
        documents.add(topic["request"])
        documents.update(questions[q] for q in topic["candidates"])
    strings=sorted(documents)
    embeddings=dict(zip(strings,sentence_vectors(cache,strings)))
    vectors={s:tokens(s) for s in strings}
    bm=BM25(questions)
    scalar_keys=("query_bm25","query_cosine","generic_cosine","jaccard","log_query_length","log_question_length",
                 "query_token_coverage","question_token_coverage")

    def scalars(request,qid):
        q=questions[qid]
        x,y=vectors[request],vectors[q]
        a,b=set(x),set(y)
        n=len(a&b)
        return [bm.score(x,y),float(embeddings[request]@embeddings[q]),float(embeddings[questions[generic]]@embeddings[q]),
                n/max(1,len(a|b)),math.log1p(len(x)),math.log1p(len(y)),n/max(1,len(a)),n/max(1,len(b))]

    train_keys=list(labels)
    dev_keys=[(tid,q) for tid,t in test.items() for q in t["candidates"]]
    if not dev_keys:
        raise ValueError("No structurally eligible held-out questions")
    s_train=np.array([scalars(train[t]["request"],q) for t,q in train_keys])
    s_dev=np.array([scalars(test[t]["request"],q) for t,q in dev_keys])
    scaler=StandardScaler()
    train_blocks=[scaler.fit_transform(s_train)]
    dev_blocks=[scaler.transform(s_dev)]
    train_words=[questions[q] for _,q in train_keys]
    dev_words=[questions[q] for _,q in dev_keys]
    for analyzer,bounds in (("word",(1,2)),("char_wb",(3,5))):
        v=TfidfVectorizer(analyzer=analyzer,ngram_range=bounds,min_df=2,sublinear_tf=True)
        train_blocks.append(v.fit_transform(train_words))
        dev_blocks.append(v.transform(dev_words))
    topic_counts=Counter(t for t,_ in train_keys)
    weights=np.array([1/topic_counts[t] for t,_ in train_keys])
    weights/=weights.mean()
    model=Ridge(alpha=10.,solver="lsqr",tol=1e-8)
    model.fit(sparse.hstack(train_blocks,format="csr"),[labels[k] for k in train_keys],sample_weight=weights)
    predictions=model.predict(sparse.hstack(dev_blocks,format="csr"))
    candidates={entry:(float(predictions[i]),s_dev[i,0],s_dev[i,2]) for i,entry in enumerate(dev_keys)}
    choices=[]
    for tid,topic in test.items():
        options=topic["candidates"]
        def best(index):
            return min(options,key=lambda q:(-candidates[tid,q][index],q))
        learned=best(0)
        estimate=candidates[tid,learned][0]
        choices.append({"topic_id":tid, "facets":topic["facets"],"candidates":options,
                        "selectors":{"learned":learned,"bm25":best(1),"generic":generic if generic in options else best(2)},
                        "learned_predicted_gain":round(estimate,10),"asked_if_positive":estimate>0})
    write(out/"choices.json",choices)
    write(out/"fit.json",{"train_frame":train_frame,"heldout_frame":test_frame,
          "train_topics_with_labels":len(topic_counts),"labeled_train_question_rows":len(train_keys),
          "asked_question_features":len(model.coef_),"numeric_features":scalar_keys,
          "generic_train_qid":generic,"generic_training_topic_count":len(reuse[generic]),
          "generic_exact_availability":sum(generic in t["candidates"] for t in test.values()),
          "choices_sha256":sha((out/"choices.json").read_bytes())})
    print("Frozen decisions",len(choices),sha((out/"choices.json").read_bytes()),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.cache,a.out)
