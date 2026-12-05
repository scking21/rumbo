"""Construct matched conversational inputs without consulting current answer annotations."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import urllib.request

from tokenizers import Tokenizer

from reader import ids_key

HERE=Path(__file__).resolve().parent
TOKENIZER_SHA="d7af4599a1914d04aaf44839418757f40ccca4c78033edeba369484978378335"
DATA_SHA="dfa367a9733ce53222918d0231d9b3bedc2b8ee831a2845f62dfc70701f2540a"
PREV_Q_LIMIT=32
PREV_A_LIMIT=16
PRONOUN=re.compile(r"\b(?:he|him|his|she|her|hers|they|them|their|theirs|it|its)\b",re.I)
INSTRUCTION="Answer the current question briefly using the passage. If the answer cannot be found, say unknown."
PRIMARY=("none","previous_question","previous_exchange","stale_exchange","stale_answer","model_previous_exchange")
FIRST_FOLLOW=("none","previous_question","previous_exchange","model_previous_exchange")


def sha(x):
    return hashlib.sha256(x if isinstance(x,bytes) else x.encode()).hexdigest()


def cjson(row):
    return json.dumps(row,sort_keys=True,ensure_ascii=True,separators=(",",":"))


def atomic(path,raw):
    if path.exists():
        if path.read_bytes()!=raw:
            raise ValueError("Output differs: "+str(path))
    else:
        tmp=path.with_suffix(path.suffix+".pending")
        tmp.write_bytes(raw)
        tmp.replace(path)


def read_data(data_file):
    raw=data_file.read_bytes()
    if sha(raw)!=DATA_SHA:
        raise ValueError("Official source checksum mismatch")
    stories=json.loads(raw)["data"]
    if len({s["id"] for s in stories})!=500:
        raise ValueError("Unexpected official story count")
    for s in stories:
        n=len(s["questions"])
        indices=list(range(1,n+1))
        groups=[s["questions"],s["answers"],*s["additional_answers"].values()]
        if len(groups)!=5 or any([r["turn_id"] for r in group]!=indices for group in groups):
            raise ValueError("Question and four independent answer sequences must align")
    return stories


class Prompts:
    def __init__(self,tokenizer):
        self.tokenizer=tokenizer
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        self.encode=lru_cache(maxsize=100000)(self._encode)
        self.labels={t:self.encode(t) for t in (INSTRUCTION,"Passage:","Previous question:","Previous answer:","Current question:","Answer:","none")}

    def _encode(self,text):
        return tuple(self.tokenizer.encode(text,add_special_tokens=False).ids)

    def outline(self,story,q):
        labels=self.labels
        return (labels[INSTRUCTION]+labels["Passage:"]+self.encode(story)+labels["Previous question:"],
                labels["Previous answer:"],labels["Current question:"]+self.encode(q)+labels["Answer:"]+(1,))

    def form(self,outline,prev_q=None,prev_a=None):
        q=self.labels["none"] if prev_q is None else self.encode(prev_q)[:PREV_Q_LIMIT]
        a=self.labels["none"] if prev_a is None else self.encode(prev_a)[:PREV_A_LIMIT]
        return list(outline[0]+q+outline[1]+a+outline[2])

    def dynamic(self,outline,prev_q):
        return (outline[0]+self.encode(prev_q)[:PREV_Q_LIMIT]+outline[1],outline[2])

    def dynamic_input(self,spec,predicted_answer):
        return list(spec[0]+self.encode(predicted_answer)[:PREV_A_LIMIT]+spec[1])


def descriptor(ids):
    return {"id":ids_key(ids),"tokens":len(ids)}


def plan(story, prompts):
    story_id=story["id"]
    part="calibration" if int(sha("coqa-history-split-v1|"+story_id),16)%5==0 else "test"
    qs=[q["input_text"] for q in story["questions"]]
    # The original conversation's preceding answer can enter history. No current
    # answer, additional annotation, span_start or rationale enters an input.
    historical=[a["input_text"] for a in story["answers"]]
    output={"id":story_id,"source":story["source"],"story_sha256":sha(story["story"]),"split":part,"turns":[]}
    material=[]
    def hist_len(t):
        return min(len(prompts.encode(qs[t])),PREV_Q_LIMIT)+min(len(prompts.encode(historical[t])),PREV_A_LIMIT)
    for i,q in enumerate(qs):
        t=i+1
        shape="opening" if i==0 else ("first_followup" if i==1 else "earlier_turn_control")
        origin=prompts.outline(story["story"],q)
        static={"none":prompts.form(origin)}
        dynamic=None
        item={"turn":t,"cohort":shape,"question_sha256":sha(q),"third_person_form":bool(PRONOUN.search(q))}
        if i:
            prior_q,prior_a=qs[i-1],historical[i-1]
            static.update(previous_question=prompts.form(origin,prior_q),previous_exchange=prompts.form(origin,prior_q,prior_a))
            dynamic=prompts.dynamic(origin,prior_q)
            item["previous_turn"]=i
            item["truncated_prior_question"]=len(prompts.encode(prior_q))>PREV_Q_LIMIT
            item["truncated_prior_answer"]=len(prompts.encode(prior_a))>PREV_A_LIMIT
            item["dynamic_skeleton"]={"prefix":ids_key(dynamic[0]),"suffix":ids_key(dynamic[1]),
                                      "maximum_tokens":len(dynamic[0])+len(dynamic[1])+PREV_A_LIMIT,
                                      "prior_no_history_input":output["turns"][-1]["static"]["none"]["id"]}
            if i>=2:
                target=hist_len(i-1)
                older=min(range(i-1),key=lambda j:(abs(hist_len(j)-target),sha(f"coqa-history-donor-v1|{story_id}|{t}|{j+1}")))
                item["stale_turn"]=older+1
                item["history_length_difference"]=hist_len(older)-target
                static.update(stale_exchange=prompts.form(origin,qs[older],historical[older]),
                              stale_answer=prompts.form(origin,prior_q,historical[older]))
        item["static"]={k:descriptor(x) for k,x in static.items()}
        reason="eligible"
        if max(len(x) for x in static.values())>512:
            reason="static_over_512"
        elif dynamic and item["dynamic_skeleton"]["maximum_tokens"]>512:
            reason="reserve_for_model_previous_answer_over_512"
        elif dynamic and output["turns"][-1]["static"]["none"]["tokens"]>512:
            reason="predecessor_no_history_over_512"
        item["status"]=reason
        output["turns"].append(item)
        material.append((static,dynamic))
    return output,material


def snapshot(stories,prompts):
    ordered=sorted(stories,key=lambda s:sha("coqa-history-order-v1|"+s["id"]))
    rows=[]
    roots=defaultdict(set)
    totals=defaultdict(Counter)
    requested=set()
    arm_instances=0
    dynamic_count=0
    for story in ordered:
        row,_=plan(story,prompts)
        rows.append(row)
        for t in row["turns"]:
            label=(row["split"],t["cohort"])
            totals[label][t["status"]]+=1
            if t["status"]!="eligible":
                continue
            roots[label].add(row["id"])
            static=t["static"]
            requested.update(r["id"] for r in static.values())
            arm_instances+=len(static)
            if t.get("dynamic_skeleton"):
                dynamic_count+=1
                arm_instances+=1
                requested.add(t["dynamic_skeleton"]["prior_no_history_input"])
    data="".join(cjson(r)+"\n" for r in rows).encode()
    meta={"source_sha256":DATA_SHA,"tokenizer_sha256":TOKENIZER_SHA,"manifest_sha256":sha(data),
          "story_split":dict(Counter(r["split"] for r in rows)), "eligible_arms":arm_instances,
          "distinct_static_or_support_inferences":len(requested),"dynamic_instances":dynamic_count,
          "coverage":{a+"_"+b:{"turns":dict(v),"eligible_stories":len(roots[a,b])} for (a,b),v in totals.items()}}
    return data,meta


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["freeze","verify"])
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--tokenizer",type=Path,required=True)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    a=p.parse_args()
    if sha(a.tokenizer.read_bytes())!=TOKENIZER_SHA:raise ValueError("Tokenizer mismatch")
    data,meta=snapshot(read_data(a.data),Prompts(Tokenizer.from_file(str(a.tokenizer))))
    if a.action=="freeze":
        a.evidence.mkdir(parents=True,exist_ok=True)
        atomic(a.evidence/"panel.jsonl",data)
        meta["utc"]=datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        atomic(a.evidence/"freeze.json",(json.dumps(meta,indent=2,sort_keys=True)+"\n").encode())
    else:
        stored=json.loads((a.evidence/"freeze.json").read_bytes())
        stored.pop("utc")
        if stored!=meta or data!=(a.evidence/"panel.jsonl").read_bytes():raise ValueError("Reconstruction mismatch")
    print(json.dumps(meta,indent=2,sort_keys=True))
