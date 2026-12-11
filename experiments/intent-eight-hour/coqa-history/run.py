"""Execute the registered six-arm conversational reader. Raw outputs stay in scratch."""
from argparse import ArgumentParser
from contextlib import closing
from datetime import datetime,timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid

from tokenizers import Tokenizer
import onnxruntime as ort
import numpy as np

from fetch import check
from panel import HERE,Prompts,read_data,plan,cjson,sha,atomic
from reader import sessions,generate,ids_key


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def update(path,row):
    tmp=path.with_suffix(".pending")
    tmp.write_text(cjson(row)+"\n")
    tmp.replace(path)


def verify(evidence):
    hashes=json.loads((evidence/"registration.json").read_bytes())
    for name,want in hashes.items():
        path=HERE/name
        if sha(path.read_bytes())!=want:
            raise ValueError("Registered artifact changed: "+name)
    return hashes


def run(a,db):
    mark=utc()
    t0,c0=time.perf_counter(),time.process_time()
    seal=verify(a.evidence)
    assets=json.loads((HERE/"assets.json").read_bytes())
    check(a.data_dir,assets["data"])
    check(a.model_dir,assets["model"])
    frames=(a.evidence/"panel.jsonl").read_text().splitlines()
    frame_info=json.loads((a.evidence/"freeze.json").read_bytes())
    if sha((a.evidence/"panel.jsonl").read_bytes())!=frame_info["manifest_sha256"]:
        raise ValueError("Panel differs")
    stories=sorted(read_data(a.data_dir/"coqa-dev-v1.0.json"),key=lambda s:sha("coqa-history-order-v1|"+s["id"]))
    tok=Tokenizer.from_file(str(a.model_dir/"tokenizer.json"))
    prompts=Prompts(tok)
    config={"registration_sha256":sha(cjson(seal)),"manifest":frame_info["manifest_sha256"],"runner":sha(Path(__file__).read_bytes()),
            "onnxruntime":ort.__version__,"numpy":np.__version__,"inference_threads":2}
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS generations(input TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS arms(story TEXT,turn INTEGER,arm TEXT,input TEXT NOT NULL,dependency TEXT, PRIMARY KEY(story,turn,arm))")
    db.execute("INSERT OR IGNORE INTO metadata VALUES('config',?)",(cjson(config),))
    if db.execute("SELECT value FROM metadata WHERE key='config'").fetchone()[0]!=cjson(config):
        raise ValueError("Incompatible resume")
    stored={k:json.loads(v) for k,v in db.execute("SELECT input,payload FROM generations")}
    old=len(stored)
    if (a.evidence/"timing.json").exists():
        receipt=json.loads((a.evidence/"timing.json").read_bytes())
        if (receipt["config"]!=config or receipt["unique_calls"]!=old
                or receipt["arm_instances"]!=db.execute("SELECT COUNT(*) FROM arms").fetchone()[0]
                or receipt["generation_digest"]!=sha((a.evidence/"generation-receipts.jsonl").read_bytes())
                or receipt["arms_digest"]!=sha((a.evidence/"arms.jsonl").read_bytes())):
            raise ValueError("Previously exported evidence or journal changed")
        print("Verified complete generation and arm journals.",flush=True)
        return
    wall=sum(g["wall_seconds"] for g in stored.values())
    cpu=sum(g["cpu_seconds"] for g in stored.values())
    active=uuid.uuid4().hex
    models=sessions(a.model_dir)
    started=utc()
    expected_arms=frame_info["eligible_arms"]
    needed=set()
    arm_index={}
    def get(ids):
        nonlocal wall,cpu
        key=ids_key(ids)
        needed.add(key)
        if key not in stored:
            began=utc()
            g=generate(models,ids,tok)
            g.update(tokens=len(ids),start_utc=began,end_utc=utc(),run=active)
            db.execute("INSERT INTO generations VALUES(?,?)",(key,cjson(g)))
            stored[key]=g; wall+=g["wall_seconds"]; cpu+=g["cpu_seconds"]
        return key,stored[key]
    def route(story,turn,arm,key,dependency=None):
        r=(story,turn,arm)
        if r in arm_index:
            raise ValueError("Repeated arm")
        arm_index[r]=(key,dependency)
        db.execute("INSERT OR IGNORE INTO arms VALUES(?,?,?,?,?)",(*r,key,dependency))
    def checkpoint(position,turn,journal=False):
        r={"utc":utc(),"run":active,"pid":os.getpid(),"started_utc":mark,"model_ready_utc":started,
           "story_position":position,"stories":len(stories),"last_turn":turn,
           "arm_instances":len(arm_index),"expected_arm_instances":expected_arms,"unique_calls":len(stored),
           "reuse_at_start":old,"inference_wall_seconds":wall,"inference_cpu_seconds":cpu,
           "session_elapsed_seconds":time.perf_counter()-t0,"session_cpu_seconds":time.process_time()-c0}
        update(a.output/"progress.json",r)
        if journal:
            with (a.output/"checkpoints.jsonl").open("a") as f: f.write(cjson(r)+"\n")
            print(cjson(r),flush=True)
    for n,(story,want) in enumerate(zip(stories,frames,strict=True),1):
        row,inputs=plan(story,prompts)
        if cjson(row)!=want:
            raise ValueError("Source input reconstruction disagrees")
        for i,(item,(static,dynamic)) in enumerate(zip(row["turns"],inputs,strict=True)):
            if item["status"]!="eligible":
                continue
            turn=item["turn"]
            for arm,ids in static.items():
                if ids_key(ids)!=item["static"][arm]["id"]:
                    raise ValueError("Static input identity")
                key,_=get(ids)
                route(row["id"],turn,arm,key)
            if dynamic:
                k,previous=get(inputs[i-1][0]["none"])
                if k!=item["dynamic_skeleton"]["prior_no_history_input"]:
                    raise ValueError("Missing or altered prior model source")
                ids=prompts.dynamic_input(dynamic,previous["text"])
                if len(ids)>item["dynamic_skeleton"]["maximum_tokens"]:
                    raise ValueError("Dynamic input budget")
                key,_=get(ids)
                route(row["id"],turn,"model_previous_exchange",key,k)
            checkpoint(n,turn)
        if n%10==0 or n==len(stories) or n==1:
            checkpoint(n,len(row["turns"]),True)
    recorded={(st,turn,arm):(k,dep) for st,turn,arm,k,dep in db.execute("SELECT * FROM arms")}
    if arm_index!=recorded or needed!=stored.keys() or len(arm_index)!=expected_arms:
        raise ValueError("Incomplete or extraneous generations")
    # Generations may copy passage wording. Preserve output text and token IDs in SQLite only.
    pub=[]
    for k,g in stored.items():
        clean={key:val for key,val in g.items() if key not in ("text","generated_ids")}
        pub.append({"input":k,"text_sha256":sha(g["text"]),"generated_tokens_sha256":ids_key(g["generated_ids"]),**clean})
    public="".join(cjson(r)+"\n" for r in pub).encode()
    routes="".join(cjson({"story":st,"turn":turn,"arm":arm,"input":k,"prior_model_input":dep})+"\n"
                   for (st,turn,arm),(k,dep) in sorted(arm_index.items())).encode()
    used_arm={k for k,_ in arm_index.values()}
    receipt={"config":config,"unique_calls":len(pub),"arm_instances":len(arm_index),"support_only_inputs":len(needed-used_arm),
             "model_steps":sum(g["steps"] for g in stored.values()),"unique_at_cap_without_eos":sum(not g["ended_eos"] for g in stored.values()),
             "first_utc":min(g["start_utc"] for g in stored.values()),"last_utc":max(g["end_utc"] for g in stored.values()),
             "inference_wall_seconds":wall,"inference_cpu_seconds":cpu,"generation_digest":sha(public),"arms_digest":sha(routes)}
    atomic(a.evidence/"generation-receipts.jsonl",public)
    atomic(a.evidence/"arms.jsonl",routes)
    atomic(a.evidence/"timing.json",(json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode())
    atomic(a.evidence/"checkpoints.jsonl",(a.output/"checkpoints.jsonl").read_bytes())
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    print(cjson(receipt),flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("data-dir","model-dir","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with (args.output/"worker.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with closing(sqlite3.connect(args.output/"model.sqlite",isolation_level=None)) as db:
            run(args,db)
