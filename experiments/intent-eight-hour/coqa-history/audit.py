"""Repeat 60 source-selected model calls in fresh sessions, outside primary compute totals."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
import sqlite3

from tokenizers import Tokenizer

from panel import HERE,PRIMARY,Prompts,atomic,read_data,plan,sha
from reader import sessions,generate,ids_key


def run(data,model_dir,database,evidence):
    tok=Tokenizer.from_file(str(model_dir/"tokenizer.json"))
    prompts=Prompts(tok)
    db=sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True)
    pred={k:json.loads(g) for k,g in db.execute("SELECT input,payload FROM generations")};db.close()
    routes={(r["story"],r["turn"],r["arm"]):r for s in (evidence/"arms.jsonl").read_bytes().splitlines() for r in [json.loads(s)]}
    candidates=defaultdict(list)
    sources=read_data(data)
    manifests={r["id"]:r for s in (evidence/"panel.jsonl").read_bytes().splitlines() for r in [json.loads(s)]}
    for story in sources:
        m=manifests[story["id"]]
        if m["split"]!="test":continue
        for row in m["turns"]:
            if row["cohort"]!="earlier_turn_control" or row["status"]!="eligible":continue
            t=row["turn"]
            for arm in PRIMARY:
                priority=sha(f"coqa-repeat-v1|{story['id']}|{t}|{arm}")
                candidates[story["source"],arm].append((priority,m["id"],t,arm))
    selection={(sid,t,arm) for values in candidates.values() for _,sid,t,arm in sorted(values)[:2]}
    if len(selection)!=60:
        raise ValueError("Missing an audit stratum")
    eligible_stories={s for s,_,_ in selection}
    models=sessions(model_dir)
    results=[]
    for story in sources:
        sid=story["id"]
        if sid not in eligible_stories:continue
        _,material=plan(story,prompts)
        for story_id,t,arm in sorted(selection):
            if story_id!=sid:continue
            route=routes[sid,t,arm];stat,dyn=material[t-1]
            if arm=="model_previous_exchange":
                precursor=ids_key(material[t-2][0]["none"])
                if precursor!=route["prior_model_input"]:raise ValueError("Dynamic dependency mismatch")
                ids=prompts.dynamic_input(dyn,pred[precursor]["text"])
            else:
                ids=stat[arm]
            if ids_key(ids)!=route["input"]:raise ValueError("Fresh input differs")
            old=pred[route["input"]]; answer=generate(models,ids,tok)
            results.append({"story":sid,"turn":t,"arm":arm,"input":route["input"],"raw_sha_matched":sha(answer["text"])==sha(old["text"]),
                            "generated_ids_matched":answer["generated_ids"]==old["generated_ids"],"steps_match":answer["steps"]==old["steps"],
                            "absolute_confidence_delta":abs(answer["mean_logprob"]-old["mean_logprob"]),
                            "wall_seconds":answer["wall_seconds"],"cpu_seconds":answer["cpu_seconds"]})
    out={"n":len(results),"all_token_sequences_reproduced":all(x["generated_ids_matched"] for x in results),
         "wall_seconds":sum(x["wall_seconds"] for x in results),"cpu_seconds":sum(x["cpu_seconds"] for x in results),
         "max_confidence_difference":max(x["absolute_confidence_delta"] for x in results),"calls":results}
    if not all(r["raw_sha_matched"] and r["steps_match"] for r in results) or not out["all_token_sequences_reproduced"]:
        raise ValueError("Inference repeat differs")
    atomic(evidence/"audit.json",(json.dumps(out,sort_keys=True,indent=2)+"\n").encode())
    print("Repeated",len(results),"actual generations with matching tokens and raw answer digests.")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for field in ("data","model-dir","database"):p.add_argument("--"+field,type=Path,required=True)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    a=p.parse_args();run(a.data,a.model_dir,a.database,a.evidence)
