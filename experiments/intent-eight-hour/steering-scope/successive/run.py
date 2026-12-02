"""First submissions, executable queue edits, and second-stage capture seals."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

HERE=Path(__file__).resolve().parent
KINDS=("personal_undo","team_undo","explicit","ambiguous")
FIRST=("copper","birch","slate","linen")
LATE={"hidden":("mint","sand","clay","reed"),"visible":("ash","lake","pine","gold")}


def wire(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()


def pretty(v):
    return (json.dumps(v,indent=2,sort_keys=True,ensure_ascii=False)+"\n").encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def emit(name,data,mode):
    path=HERE/name
    if mode=="capture":
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
    elif path.read_bytes()!=data:
        raise SystemExit("Replay mismatch: "+name)


def check(value,message):
    if not value:
        raise ValueError(message)


def duplicate_guard(items):
    out=dict(items)
    check(len(out)==len(items),"duplicate JSON key")
    return out


def raw_return(desk):
    raw=(HERE/"returns"/(desk+".json")).read_bytes()
    try:
        parsed=json.loads(raw,object_pairs_hook=duplicate_guard)
    except ValueError:
        parsed={}
    return raw,parsed if isinstance(parsed,dict) else {}


def state(board,base):
    workers=base["workers"]
    check(isinstance(board,dict) and set(board)=={"team",*workers},"missing/extra queue")
    for lane,task in board.items():
        check(isinstance(task,str),"invalid task type")
        if task=="WAIT" or lane=="team" and task=="STOP":
            continue
        check(task in base["catalog"],"unknown task")
        check(lane=="team" or base["catalog"][task][1]==lane,"personal task belongs to another worker")
    check(board["team"]!="STOP" or all(board[w]=="WAIT" for w in workers),"whole stop leaves a running personal queue")
    return dict(board)


def apply(proposal,before,base,first,record):
    record.write_bytes(pretty(before))
    out={"accepted":False,"op":"invalid","state":before,"size":len(wire(proposal)),"reason":None}
    try:
        check(out["size"]<=900 and isinstance(proposal,dict),"invalid or oversized proposal")
        if not first and proposal.get("op")=="ask":
            check(set(proposal)=={"op","focus","question"},"invalid question fields")
            check(proposal["focus"] in ("prior-team","prior-person","team-or-person"),"invalid question focus")
            check(isinstance(proposal["question"],str) and proposal["question"].strip(),"empty question")
            out.update(accepted=True,op="ask",focus=proposal["focus"],question=proposal["question"])
        else:
            check(set(proposal)==({"set"} if first else {"op","set"}),"invalid edit fields")
            check(first or proposal["op"]=="apply","unknown operation")
            changes=proposal["set"]
            check(isinstance(changes,dict) and set(changes)<=before.keys(),"unknown queue assignment")
            after=state({**before,**changes},base)
            tmp=record.with_suffix(".next")
            tmp.write_bytes(pretty(after))
            tmp.replace(record)
            out.update(accepted=True,op="apply",state=after)
    except (ValueError,TypeError,KeyError) as err:
        out["reason"]=str(err)
    assert json.loads(record.read_bytes())==out["state"]
    out["state_sha256"]=sha(record.read_bytes())
    return out


def bank():
    return [b for prefix in ("U","V") for b in json.loads((HERE/f"authors/{prefix}-public.json").read_bytes())]


def keys():
    return {b["base"]:b for p in ("U","V") for b in json.loads((HERE/f"authors/{p}-key.json").read_bytes())}


def cases():
    bnk=bank()
    entries={}
    for a,p in enumerate(("U","V")):
        for f,kind in enumerate(KINDS):
            found=[b for b in bnk if b["base"].startswith(p) and b["kind"]==kind]
            assert len(found)==1
            b=found[0]
            assert len(b["initial"])==2 and len(b["workers"])==2
            for w,initial in enumerate(b["initial"]):
                state(initial,b)
                k=sha(("successive-native/"+b["base"]+"/"+str(w)).encode())[:12]
                entries[k]=(b,w,(2*a+w+f)%4)
    assert len(entries)==16
    return entries


def stage_packet(files,prefix,grouped,brief):
    for desk,entries in grouped.items():
        assert len(entries)==4
        entries.sort(key=lambda e:sha((desk+"/"+e["case"]).encode()))
        files[f"packets/{prefix}/{desk}.json"]=pretty({"instructions":brief.strip(),"cases":entries})


def first_packets():
    raw=(HERE/"design/editor.md").read_text()
    shared,rest=raw.split("First update:",1)
    first,_=rest.split("Follow-up:",1)
    group={d:[] for d in FIRST}
    gold=keys()
    validation={}
    ids={}
    for k,(b,w,desk) in cases().items():
        public={c:b[c] for c in ("setting","workers","catalog")}
        group[FIRST[desk]].append({**public,"case":k,"initial":b["initial"][w],"update":b["turn1"]})
        g=gold[b["base"]]
        state(g["first"],b)
        if g["second"][w] is not None:
            state(g["second"][w],b)
        for alt in g["alternatives"]:
            state(alt,b)
        validate={"initial_world_disagreements":sum(x!=b["initial"][1-w][l] for l,x in b["initial"][w].items()),
                  "gold_first_changed_queues":sorted(l for l,x in g["first"].items() if b["initial"][w][l]!=x)}
        validation[k]=validate
        ids[k]={"base":b["base"],"world":w,"desk_index":desk}
    files={"design/assignment.json":pretty(ids),"design/validation.json":pretty(validation)}
    stage_packet(files,"first",group,shared+"First update:"+first)
    source_hashes={p.name:sha(p.read_bytes()) for p in sorted((HERE/"authors").glob("*.json"))}
    files["design/first-freeze.json"]=pretty({"sources":source_hashes,"generated":{n:sha(d) for n,d in files.items()}})
    return files


def stage(first,work):
    raw=(HERE/"design/editor.md").read_text()
    shared,rest=raw.split("First update:",1)
    follow=rest.split("Follow-up:",1)[1]
    entries=cases()
    second_group={d:[] for desks in LATE.values() for d in desks}
    rows=[]
    returns={}
    first_rows={}
    if not first:
        first_rows={r["case"]:r for r in json.loads((HERE/"evidence/first-actions.json").read_bytes())}
    for arm,desks in ({"first":FIRST} if first else LATE).items():
        for idx,desk in enumerate(desks):
            raw,proposals=raw_return(desk)
            returns[desk]=sha(raw)
            for k,(b,w,di) in entries.items():
                if di!=idx:continue
                prior=b["initial"][w] if first else first_rows[k]["outcome"]["state"]
                proposal=proposals.get(k)
                r=apply(proposal,prior,b,first,work/"queues.json")
                row={"case":k,"desk":desk,"arm":arm,"base":b["base"],"world":w,
                     "proposal":proposal,"before":prior,"outcome":r}
                rows.append(row)
                if first:
                    receipt=[{"queue":l,"before":prior[l],"after":v} for l,v in sorted(r["state"].items()) if prior[l]!=v]
                    row["receipt"]=receipt
                    for mode,late in LATE.items():
                        projected=[dict(e,before="?" if mode=="hidden" else e["before"]) for e in receipt]
                        common={c:b[c] for c in ("setting","workers","catalog")}
                        second_group[late[di]].append({**common,"case":k,"previous_user":b["turn1"],"current_state":r["state"],
                                                       "previous_applied_changes":projected,"latest_user":b["turn2"]})
    which="first" if first else "second"
    files={f"evidence/{which}-actions.json":pretty(rows)}
    if first:
        stage_packet(files,"second",second_group,shared+"Follow-up:"+follow)
    files[f"evidence/{which}-seal.json"]=pretty({"return_hashes":returns,"generated":{n:sha(d) for n,d in files.items()}})
    return files


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("stage",choices=("prep","first","second"))
    ap.add_argument("mode",choices=("capture","replay"))
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        files=first_packets() if args.stage=="prep" else stage(args.stage=="first",Path(d))
    for name,data in files.items():
        emit(name,data,args.mode)
    print(args.stage,len(files),sha(list(files.values())[-1]))


if __name__=="__main__":
    main()
