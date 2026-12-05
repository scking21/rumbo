"""Grade generated answers against all four humans, then reproduce summaries from nontext counts."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import importlib.util
import json
from pathlib import Path
import re
import sqlite3
import string

import numpy as np

from panel import HERE,read_data,sha,cjson,atomic,PRIMARY,FIRST_FOLLOW
from selection import stable_turn_id,fit_at_k,selected,retained_count

PUNCT=str.maketrans("","",string.punctuation)
ARMS=("none","previous_question","previous_exchange","stale_exchange","stale_answer","model_previous_exchange")
RISK=("none","previous_exchange","model_previous_exchange")


def normalize(s):
    return " ".join(re.sub(r"\b(a|an|the)\b"," ",s.lower().translate(PUNCT)).split())


def loo(values):
    return sum(max(values[:i]+values[i+1:]) for i in range(len(values)))/len(values)


def metrics(r):
    p=r["n_tokens"]
    exact=[v[2] for v in r["refs"]]
    f1=[(2*k/(p+g) if p and g else float(p==g)) for g,k,_ in r["refs"]]
    return {"f1":loo(f1),"em":loo(exact),"any":bool(max(exact)),"zero":not max(f1), "confidence":r["confidence"],
            "stable_id":r["stable_id"],"norm_sha":r["norm_sha"]}


def make_ledger(data_dir,database,evidence):
    official=data_dir/"evaluate-v1.0.py"
    specs=json.loads((HERE/"assets.json").read_bytes())
    if sha(official.read_bytes())!=specs["data"][official.name]["sha256"]:
        raise ValueError("Official scoring script checksum changed")
    spec=importlib.util.spec_from_file_location("coqa_public_evaluator",official)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stories={s["id"]:s for s in read_data(data_dir/"coqa-dev-v1.0.json")}
    timing=json.loads((evidence/"timing.json").read_bytes())
    generations=(evidence/"generation-receipts.jsonl").read_bytes()
    arms=(evidence/"arms.jsonl").read_bytes()
    if sha(generations)!=timing["generation_digest"] or sha(arms)!=timing["arms_digest"]:
        raise ValueError("Published inference evidence changed")
    receipts={r["input"]:r for s in generations.splitlines() for r in [json.loads(s)]}
    db=sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True)
    raw_text={k:json.loads(g)["text"] for k,g in db.execute("SELECT input,payload FROM generations")}
    db.close()
    if set(raw_text)!=set(receipts) or any(sha(v)!=receipts[k]["text_sha256"] for k,v in raw_text.items()):
        raise ValueError("Private text differs from committed model output")
    frame={r["id"]:r for s in (evidence/"panel.jsonl").read_bytes().splitlines() for r in [json.loads(s)]}
    frozen=json.loads((evidence/"freeze.json").read_bytes())
    raw=[]
    for line in arms.splitlines():
        v=json.loads(line); key,turn,arm=v["story"],v["turn"],v["arm"]; tok=v["input"]
        story=stories[key]; item=frame[key]["turns"][turn-1]
        pred=raw_text[tok]; g=receipts[tok]
        references=[story["answers"][turn-1]["input_text"],*(a[turn-1]["input_text"] for a in story["additional_answers"].values())]
        normalized=[normalize(t) for t in references]; guess=normalize(pred)
        pt=guess.split(); matches=[]
        for ref in normalized:
            gt=ref.split()
            matches.append([len(gt),sum((Counter(pt)&Counter(gt)).values()),int(guess==ref)])
        r={"id":key,"turn":turn,"cohort":item["cohort"],"third_person_form":item["third_person_form"],"domain":story["source"],
           "split":frame[key]["split"],"stable_id":stable_turn_id(key,turn),"arm":arm,"input":tok,"norm_sha":sha(guess),
           "n_tokens":len(pt),"refs":matches,"confidence":g["mean_logprob"],"ended_eos":g["ended_eos"],
           "generated_unknown":guess=="unknown", "reference_type":normalized[0] if normalized[0] in ("yes","no","unknown") else "other",
           "preceding_equals_additional_current":turn>1 and normalize(story["answers"][turn-2]["input_text"]) in normalized[1:]}
        if item["cohort"]=="earlier_turn_control":
            a=story["answers"]
            r["stale_same_as_previous"]=normalize(a[turn-2]["input_text"])==normalize(a[item["stale_turn"]-1]["input_text"])
        actual=metrics(r)
        baseline=module.CoQAEvaluator._compute_turn_score(references,pred)
        if abs(baseline["f1"]-actual["f1"])>1e-12 or abs(baseline["em"]-actual["em"])>1e-12:
            raise ValueError("Official evaluation and per-reference overlap replay differ")
        raw.append(r)
    if len(raw)!=frozen["eligible_arms"] or len({(r["id"],r["turn"],r["arm"]) for r in raw})!=len(raw):
        raise ValueError("Inconsistent graded cohort")
    return raw


def avg(vals):
    return float(np.mean(vals)) if vals else None


def summary(rows):
    return {"n":len(rows),"mean_f1":avg([r["f1"] for r in rows]),"mean_em":avg([r["em"] for r in rows]),
            "match_any":sum(r["any"] for r in rows),"zero_f1":sum(r["zero"] for r in rows)}


def paired(rows,a,b,bootstrap=False):
    # Positive effects favor arm a. All draws weight each observed turn equally.
    delta=np.array([[r[a]["f1"]-r[b]["f1"],r[a]["em"]-r[b]["em"]] for r in rows])
    result={"n":len(rows),"delta_f1":float(delta[:,0].mean()),"delta_em":float(delta[:,1].mean()),
            "f1_gains":int((delta[:,0]>1e-12).sum()),"f1_losses":int((delta[:,0]<-1e-12).sum()),
            "from_zero_to_match_any":sum(r[b]["zero"] and r[a]["any"] for r in rows),
            "from_match_any_to_zero":sum(r[b]["any"] and r[a]["zero"] for r in rows),
            "changed_normalized_answer":sum(r[a]["norm_sha"]!=r[b]["norm_sha"] for r in rows)}
    if bootstrap:
        idx=defaultdict(list)
        for i,r in enumerate(rows):idx[r["id"]].append(i)
        groups=list(idx.values())
        size=np.array([len(x) for x in groups])
        total=np.array([delta[x].sum(axis=0) for x in groups])
        rng=np.random.default_rng(12731)
        samples=[]
        for _ in range(50):
            drawn=rng.integers(len(size),size=(100,len(size)))
            samples.append(total[drawn].sum(axis=1)/size[drawn].sum(axis=1)[:,None])
        limits=np.quantile(np.concatenate(samples),[.025,.975],axis=0).T.tolist()
        result.update(stories=len(size),f1_ci95=limits[0],em_ci95=limits[1])
    return result


def grouped(rows,arms):
    return {arm:summary([r[arm] for r in rows]) for arm in arms}


def scored_subsets(rows):
    groups=defaultdict(list)
    for r in rows:
        groups["domain_"+r["domain"]].append(r)
        groups["third_person_"+str(r["third_person_form"])].append(r)
        groups["prior_copies_current_ref_"+str(r["preceding_equals_additional_current"])].append(r)
        groups["answer_type_"+r["reference_type"]].append(r)
        groups["same_stale_answer_"+str(r["stale_same_as_previous"])].append(r)
    return {name:{"arms":grouped(items,ARMS),
                  "recorded_minus_older":paired(items,"previous_exchange","stale_exchange"),
                  "recorded_minus_none":paired(items,"previous_exchange","none")} for name,items in groups.items()}


def routing(cal,test):
    def confidence_rows(rows,arm):
        return [r[arm] for r in rows]
    ncal=sum(r["third_person_form"] for r in cal)
    lim=fit_at_k(confidence_rows(cal,"none"),ncal,False)
    exact=fit_at_k(confidence_rows(test,"none"),sum(r["third_person_form"] for r in test),False)
    rules={"third_person":lambda r:r["third_person_form"],
           "calibrated_low_confidence":lambda r:selected(r["none"],lim,False),
           "retrospective_same_budget":lambda r:selected(r["none"],exact,False)}
    res={"fit_n":len(cal),"fit_history_count":ncal,"calibration_cutoff":lim,"retrospective_cutoff":exact}
    for name,choose in rules.items():
        count=0; pairs=[]
        for r in test:
            use=choose(r)
            count+=use
            pairs.append({"id":r["id"],"none":r["none"],"policy":r["previous_exchange"] if use else r["none"]})
        res[name]={"history_uses":count,"outcomes":summary([r["policy"] for r in pairs]),
                   "versus_no_history":paired(pairs,"policy","none",True)}
    return res


def risk(cal,test):
    report={}
    for arm in RISK:
        cut=fit_at_k([r[arm] for r in cal],retained_count(len(cal)),True)
        exact=fit_at_k([r[arm] for r in test],retained_count(len(test)),True)
        out={"calibration_cutoff":cut,"calibration_retained":retained_count(len(cal))}
        for name,limit in (("deployable",cut),("retrospective_80pct",exact)):
            chosen=[r[arm] for r in test if selected(r[arm],limit,True)]
            out[name]={"answered":len(chosen),"withheld":len(test)-len(chosen),"coverage":len(chosen)/len(test),
                       "emitted_zero_f1":sum(r["zero"] for r in chosen),
                       "exact_any_per_answer":avg([r["any"] for r in chosen]),
                       "unconditional_f1":sum(r["f1"] for r in chosen)/len(test)}
        report[arm]=out
    return report


def report(ledger):
    turns={}
    for r in ledger:
        k=(r["id"],r["turn"])
        if k not in turns:
            turns[k]={key:r[key] for key in ("id","turn","cohort","domain","split","third_person_form","reference_type","preceding_equals_additional_current")}
            turns[k]["stale_same_as_previous"]=r.get("stale_same_as_previous")
        if r["arm"] in turns[k]:raise ValueError("Duplicate arm")
        turns[k][r["arm"]]=metrics(r)
    groups=defaultdict(list)
    for r in turns.values():
        groups[r["split"],r["cohort"]].append(r)
    for k,items in groups.items():items.sort(key=lambda r:(r["id"],r["turn"]))
    cal=groups["calibration","earlier_turn_control"]; test=groups["test","earlier_turn_control"]
    contrasts=[("previous_exchange","stale_exchange"),("previous_exchange","none"),("previous_exchange","previous_question"),
               ("previous_exchange","stale_answer"),("model_previous_exchange","none"),("model_previous_exchange","previous_exchange")]
    res={"calibration_n":len(cal),"primary_heldout":{"arms":grouped(test,ARMS),"contrasts":{
        a+"_minus_"+b:paired(test,a,b,True) for a,b in contrasts},"subgroups":scored_subsets(test)},
        "history_routing":routing(cal,test),"selective_confidence":risk(cal,test)}
    first=groups["test","first_followup"]
    res["first_followup"]={"arms":grouped(first,FIRST_FOLLOW),"recorded_minus_none":paired(first,"previous_exchange","none",True),
                           "model_previous_minus_none":paired(first,"model_previous_exchange","none",True)}
    res["opening"]=grouped(groups["test","opening"],("none",))
    return res


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("grade","summarize","verify"))
    p.add_argument("--database",type=Path);p.add_argument("--data-dir",type=Path)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    a=p.parse_args();file=a.evidence/"scores.jsonl"
    if a.action=="grade":
        rows=make_ledger(a.data_dir,a.database,a.evidence)
        atomic(file,"".join(cjson(r)+"\n" for r in rows).encode())
        print("Matched official CoQA scores on",len(rows),"private predictions and committed arm outputs.")
    else:
        rows=[json.loads(x) for x in file.read_bytes().splitlines()]
        output=(json.dumps(report(rows),indent=2,sort_keys=True)+"\n").encode()
        if a.action=="summarize":atomic(a.evidence/"summary.json",output)
        elif (a.evidence/"summary.json").read_bytes()!=output:raise ValueError("Metric reconstruction differs")
        print("Reconstructed all registered comparisons from public reference overlaps.")
