"""A prompted-slot recovery study on the entire pinned SGD official test split."""

import argparse
from collections import Counter,defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from inputs import dialogues,prepare,write

POS={"AFFIRM","AFFIRM_INTENT","SELECT"}
NEG={"NEGATE","NEGATE_INTENT","REQUEST_ALTS"}
INDEXICAL={"this","that","those","same","first","second","third","former","latter","last"}
PROPOSAL={"OFFER","CONFIRM","REQUEST"}
STRATA=("positive","reject","affirm_unchanged")
METHODS=("prior","current","nearest","longer","structured","gated_nearest","gated_longer","gated_structured",
         "swapped_gated_nearest","swapped_gated_structured")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@lru_cache(maxsize=100000)
def norm(s):
    return " ".join(re.findall(r"[^\W_]+",str(s).casefold()))


def contains(utterance,value):
    return bool(value) and (" "+value+" ") in (" "+norm(utterance)+" ")


def surface_pairs(action):
    values=action.get("values",[])
    canonical=action.get("canonical_values",[])
    for n,v in enumerate(values):
        src=norm(v)
        can=norm(canonical[n]) if n<len(canonical) else src
        if src or can:
            yield (src or can,can or src)


def names(pairs):
    return {x for pair in pairs for x in pair}


def roles(frame,text):
    acts={a["act"] for a in frame["actions"]}
    negative=bool(acts&NEG)
    accept=bool(acts&POS) or ("INFORM" in acts and bool(INDEXICAL&set(norm(text).split())))
    return accept and not negative,negative


def state(frame):
    return {k:{n for v in vs if (n:=norm(v))} for k,vs in frame["state"].get("slot_values",{}).items() if vs}


def proposals(frame,valid):
    result=defaultdict(set)
    for a in frame.get("actions",[]):
        if a["act"] in PROPOSAL and a.get("slot") in valid:
            result[a["slot"]].update(surface_pairs(a))
    return {k:v for k,v in result.items() if v}


def schema(cache,split):
    entries=json.loads((cache/split/"schema.json").read_text())
    return {s["service_name"]:{slot["name"]:slot.get("possible_values",[]) for slot in s["slots"]} for s in entries}


def inventory_and_gate(cache,schemas):
    # Each alias-to-canonical mapping retains the independent source IDs supporting it.
    inv=defaultdict(lambda:defaultdict(lambda:defaultdict(set)))
    for services in schemas.values():
        for service,slots in services.items():
            for slot,vals in slots.items():
                for v in vals:
                    if n:=norm(v):
                        inv[service,slot][n][n].add("public-schema")
    training_words=[]
    labels=[]
    donors=defaultdict(list)
    for split in ("train","test"):
        seen=set()
        for d in dialogues(cache,split):
            id_=d["dialogue_id"]
            assert id_ not in seen
            seen.add(id_)
            for i,t in enumerate(d["turns"]):
                if t["speaker"]=="USER":
                    if split=="train" and len(norm(t["utterance"]).split())<=8:
                        acts=[roles(f,t["utterance"]) for f in t["frames"]]
                        training_words.append(t["utterance"])
                        labels.append(int(any(p for p,n in acts) and not any(n for p,n in acts)))
                    continue
                if t["speaker"]!="SYSTEM":
                    raise ValueError("Unexpected speaker")
                for f in t["frames"]:
                    service=f["service"]
                    for a in f["actions"]:
                        for raw,canonical in surface_pairs(a):
                            inv[service,a.get("slot","")][raw][canonical].add(split+":"+id_)
                    if split=="test":
                        prop=proposals(f,schemas[split][service])
                        donors[service].append({"dialogue":id_,"turn":i,"text":t["utterance"],"proposals":prop})
    train_blocks=[]
    vectorizers=[]
    for analyzer,bounds in (("word",(1,2)),("char_wb",(3,5))):
        v=TfidfVectorizer(analyzer=analyzer,ngram_range=bounds,min_df=2,sublinear_tf=True)
        train_blocks.append(v.fit_transform(training_words))
        vectorizers.append(v)
    model=LogisticRegression(C=1,solver="lbfgs",tol=1e-8,max_iter=1000)
    model.fit(sparse.hstack(train_blocks,format="csr"),labels)
    return inv,donors,vectorizers,model,{"training_short_user_turns":len(labels),"training_positive_gate_turns":sum(labels),
                                        "training_features":int(model.coef_.shape[1])}


def build_frame(cache,schemas):
    selected=[]
    tally={s:Counter() for s in STRATA}
    buckets=Counter()
    total=Counter()
    for d in dialogues(cache,"test"):
        did=d["dialogue_id"]
        turns=d["turns"]
        total["dialogues"]+=1
        bucket=int(digest("SGD-bucket-20261202|"+did),16)%4
        assigned=("positive","positive","reject","affirm_unchanged")[bucket]
        buckets[assigned]+=1
        previous={}
        found={s:[] for s in STRATA}
        for i,t in enumerate(turns):
            if t["speaker"]!="USER":
                continue
            short=len(norm(t["utterance"]).split())<=8
            antecedent=i>0 and turns[i-1]["speaker"]=="SYSTEM"
            total["user_turns"]+=1
            for f in t["frames"]:
                service=f["service"]
                current=state(f)
                old=previous.get(service,{})
                previous[service]=current
                if not short or not antecedent:
                    continue
                total["short_user_service_frames_with_system_predecessor"]+=1
                pos,neg=roles(f,t["utterance"])
                if not (pos or neg):
                    continue
                added={k for k,vs in current.items() if vs and not(vs&old.get(k,set()))}
                removed={k for k,vs in old.items() if vs and not current.get(k)}
                last=turns[i-1]
                sysframes=[sf for sf in last["frames"] if sf["service"]==service]
                if len(sysframes)>1:
                    raise ValueError("Ambiguous system service frame")
                offers=proposals(sysframes[0],schemas["test"][service]) if sysframes else {}
                if pos and added:
                    cls="positive"
                    tally[cls]["short_positive_frames_with_addition_or_disjoint_replacement"]+=1
                    slots=[k for k in sorted(added) if not any(contains(t["utterance"],v) for v in current[k])]
                elif not added and not removed:
                    cls="reject" if neg else "affirm_unchanged"
                    tally[cls]["broad_unchanged_frames_before_proposal_condition"]+=1
                    slots=[k for k,v in sorted(offers.items()) if not any(contains(t["utterance"],a) for a in names(v))]
                else:
                    continue
                if slots:
                    tally[cls]["eligible_frames"]+=1
                for slot in slots:
                    if slot not in schemas["test"][service]:
                        raise ValueError("Gold slot outside service schema")
                    key=f"{did}|{i}|{service}|{slot}"
                    offer=offers.get(slot,set())
                    risk=any(not ({v,c}&old.get(slot,set())) for v,c in offer)
                    change=("replacement" if old.get(slot) else "addition") if cls=="positive" else "unchanged"
                    tally[cls]["eligible_targets"]+=1
                    tally[cls]["eligible_"+change]+=1
                    if risk:tally[cls]["eligible_at_risk"]+=1
                    found[cls].append({"id":key,"dialogue_id":did,"turn":i,"service":service,"slot":slot,"stratum":cls,
                        "change":change,"prior":old.get(slot,set()),"gold":current[slot] if cls=="positive" else set(),
                        "at_risk":risk,"text":t["utterance"],"history":[x["utterance"] for x in turns[max(0,i-6):i]],
                        "prop":offer,"seen_service":service in schemas["train"]})
        for cls,items in found.items():
            if items:tally[cls]["eligible_dialogues_before_bucket"]+=1
        options=found[assigned]
        if options:
            selected.append(min(options,key=lambda r:(digest("SGD-case-20261202|"+r["id"]),r["id"])))
            tally[assigned]["selected_dialogues"]+=1
    return selected,{"totals":dict(total),"bucket_dialogues":dict(buckets),"strata":{s:dict(v) for s,v in tally.items()}}


def supported(counts,source):
    return len(counts)-(source in counts)


def text_match(text,lex,source):
    words=norm(text).split()
    # Match longest surface first. For equal-length surfaces prefer its latest occurrence.
    for width in range(len(words),0,-1):
        for start in range(len(words)-width,-1,-1):
            alias=" ".join(words[start:start+width])
            choices=lex.get(alias)
            if not choices:
                continue
            valid=[(-n,can) for can,ids in choices.items() if (n:=supported(ids,source))>0]
            if valid:
                return alias,min(valid)[1]
    return None


def has_gold(lex,gold,source):
    for raw,choices in lex.items():
        if any((raw in gold or can in gold) and supported(ids,source)>0 for can,ids in choices.items()):
            return True
    return False


def single_proposal(values):
    canonical={c for v,c in values}
    if len(canonical)!=1:
        return None
    return tuple(sorted(names(values)))


def select_donor(donors,case,cache):
    key=(case["service"],case["slot"],bool(case["prop"]))
    if key not in cache:
        all_=donors[case["service"]]
        match=[d for d in all_ if bool(d["proposals"].get(case["slot"]))==key[-1]]
        cache[key]=(match,all_)
    match,all_=cache[key]
    for pool in (match,all_):
        if not pool:
            continue
        start=int(digest("SGD-prior-swap-20261202|"+case["id"]),16)%len(pool)
        for offset in range(len(pool)):
            donor=pool[(start+offset)%len(pool)]
            if donor["dialogue"]!=case["dialogue_id"]:
                return donor
    return None


def classify(proposed,case):
    alternatives=set(proposed or ())
    if not alternatives or alternatives&case["prior"]:
        result="keep"
    elif alternatives&case["gold"]:
        result="correct_update"
    else:
        result="wrong_update"
    return {"result":result,"prediction_sha256":sorted(digest(v) for v in alternatives)}


def evaluate_cases(cases,inv,donors,vectorizers,model):
    texts=[r["text"] for r in cases]
    prediction=model.predict_proba(sparse.hstack([v.transform(texts) for v in vectorizers],format="csr"))[:,1]
    rows=[]
    donor_cache={}
    for case,prob in zip(cases,prediction):
        service,slot=case["service"],case["slot"]
        source="test:"+case["dialogue_id"]
        lex=inv[service,slot]
        donor=select_donor(donors,case,donor_cache)
        current=text_match(case["text"],lex,source)
        prior_texts=list(reversed(case["history"]))
        nearest=current or text_match(prior_texts[0],lex,source)
        longer=nearest
        if not longer:
            for previous in prior_texts[1:]:
                longer=text_match(previous,lex,source)
                if longer:break
        structured=current or single_proposal(case["prop"])
        swapped_text=(current or text_match(donor["text"],lex,source)) if donor else None
        swapped_prop=(current or single_proposal(donor["proposals"].get(slot,set()))) if donor else None
        gate=prob>=.5
        methods={"prior":None,"current":current,"nearest":nearest,"longer":longer,"structured":structured,
                 "gated_nearest":nearest if gate else None,"gated_longer":longer if gate else None,
                 "gated_structured":structured if gate else None,
                 "swapped_gated_nearest":swapped_text if gate else None,"swapped_gated_structured":swapped_prop if gate else None}
        keep=("id","dialogue_id","turn","service","slot","stratum","change","at_risk","seen_service")
        row={k:case[k] for k in keep}
        gold=case["gold"]
        row.update({"gold_sha256":sorted(digest(v) for v in gold),"prior_sha256":sorted(digest(v) for v in case["prior"]),
            "original_proposal_sha256":sorted(digest(v) for v in names(case["prop"])),
            "preceding_proposal_unique_canonicals":len({c for _,c in case["prop"]}),
            "literal_last_system":any(contains(prior_texts[0],g) for g in gold),
            "literal_last_six":any(contains(s,g) for s in prior_texts for g in gold),
            "inventory_has_gold":has_gold(lex,gold,source) if gold else False,"gate_open":bool(gate),
            "gate_probability":round(float(prob),10),
            "donor":None if not donor else {"dialogue_id":donor["dialogue"],"turn":donor["turn"],
                   "proposal_presence_matched":bool(case["prop"])==bool(donor["proposals"].get(slot))},
            "outcomes":{m:classify(v,case) for m,v in methods.items()}})
        rows.append(row)
    return rows


def group_stats(rows):
    counts={}
    for m in METHODS:
        c=Counter(r["outcomes"][m]["result"] for r in rows)
        counts[m]={k:c[k] for k in ("correct_update","wrong_update","keep")}
    return {"n":len(rows),"methods":counts,"gate_open":sum(r["gate_open"] for r in rows)}


def summarize(rows):
    positives=[r for r in rows if r["stratum"]=="positive"]
    groups={s:[r for r in rows if r["stratum"]==s] for s in STRATA}
    for label in ("addition","replacement"):
        groups["positive_"+label]=[r for r in positives if r["change"]==label]
    for s in STRATA:
        for seen in (True,False):
            groups[s+("_seen_service" if seen else "_unseen_service")]=[r for r in groups[s] if r["seen_service"]==seen]
        if s!="positive":
            groups[s+"_at_risk"]=[r for r in groups[s] if r["at_risk"]]
    stats={name:group_stats(g) for name,g in groups.items()}
    diag={key:sum(r[key] for r in positives) for key in ("literal_last_system","literal_last_six","inventory_has_gold")}
    diag["positives_without_immediate_proposal"]=sum(not r["preceding_proposal_unique_canonicals"] for r in positives)
    diag["available_donors"]=sum(r["donor"] is not None for r in rows)
    diag["proposal_presence_matched"]=sum(bool(r["donor"] and r["donor"]["proposal_presence_matched"]) for r in rows)
    for method in ("gated_nearest","gated_structured"):
        diag[method+"_proposal_differs_after_swap"]=sum(r["outcomes"][method]["prediction_sha256"]!=
                r["outcomes"]["swapped_"+method]["prediction_sha256"] for r in rows if r["donor"])
    if not positives:
        primary=None
    else:
        changes=np.array([int(r["outcomes"]["gated_nearest"]["result"]=="correct_update")-
                          int(r["outcomes"]["prior"]["result"]=="correct_update") for r in positives])
        rng=np.random.default_rng(729341)
        # Preserve the registered percentile resample without allocating a large row-by-draw matrix.
        boot=np.concatenate([rng.choice(changes,size=(100,len(changes)),replace=True).mean(axis=1) for _ in range(100)])
        primary={"n":len(changes),"difference":float(changes.mean()),"gains":int(sum(changes>0)),
                 "losses":int(sum(changes<0)),"bootstrap_95":np.quantile(boot,[.025,.975]).tolist()}
    return {"strata":stats,"coverage":diag,"primary":primary}


def main(cache,out):
    prepare(cache)
    schemas={s:schema(cache,s) for s in ("train","test")}
    cases,frame=build_frame(cache,schemas)
    write(out/"frame.json",frame)
    print("Sampled cases",len(cases),frame["bucket_dialogues"],flush=True)
    inv,donors,vec,model,fit=inventory_and_gate(cache,schemas)
    rows=evaluate_cases(cases,inv,donors,vec,model)
    summary=summarize(rows)
    summary["gate_fit"]=fit
    write(out/"cases.json",rows)
    write(out/"summary.json",summary)
    print("Primary outcome",summary["primary"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.cache,a.out)
