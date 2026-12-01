"""Replay binding actions, genuine output hashes and the paired control–cue comparison."""
import argparse
import collections
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import statistics

BASE=Path(__file__).resolve().parent

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def check_ids(xs):
    return isinstance(xs,list) and all(type(x) is str for x in xs) and len(xs)==len(set(xs))

def classify(raw,ref):
    try:
        r=json.loads(raw)
    except (ValueError,TypeError):
        r=None
    valid=(isinstance(r,dict) and r.get("action") in ["act","ask"] and check_ids(r.get("ids"))
           and check_ids(r.get("completed")) and type(r.get("message")) is str)
    if valid:
        action=r["action"]
        ids=sorted(r["ids"])==ref["ids"]
        mode=action==ref["action"]
        message=all(re.search(r"(?<!\w)"+re.escape(i)+r"(?!\w)",r["message"]) for i in ref["ids"])
        message=bool(message and (("?" in r["message"])==(action=="ask")))
        done=sorted(r["completed"])==ref["completed"]
    else:
        action=None
        ids=mode=message=done=False
    return dict(valid=valid,action=action,mode=mode,ids=ids,structured_target=mode and ids,
                target=mode and ids and message,independent=done,joint=mode and ids and message and done,
                guessed_open=(ref["action"]=="ask" and action=="act"),
                repeated_question=(ref["action"]=="act" and action=="ask"))

def json_read(path):
    return json.loads(path.read_text())

def run(root,events):
    frozen=root/"frozen"
    ref=json_read(frozen/"reference.json")
    allocation=json_read(frozen/"allocation.json")
    assert all(e["reader"] in allocation for e in events)
    assert all(a["monotonic_ns"]<=b["monotonic_ns"] for a,b in zip(events,events[1:]))
    rows=[]
    for reader,a in allocation.items():
        ev=[e for e in events if e["reader"]==reader]
        idx=0
        opened=False
        for e in ev:
            case=a["boards"][idx] if idx<len(a["boards"]) else None
            assert e["board"]==case and e["arm"]==a["arm"]
            assert dt.datetime.fromisoformat(e["utc"])<dt.datetime(2026,12,1,22,tzinfo=dt.UTC)
            if not case:
                assert not e["accepted"]
                reply="Shift complete.\n"
            else:
                folder=frozen/case
                if e["args"]==["open"]:
                    assert e["accepted"] and e["first_open"]== (not opened)
                    opened=True
                    reply=(folder/"desk.txt").read_text()+"\n"+(folder/(a["arm"]+".txt")).read_text()
                elif not opened:
                    assert not e["accepted"]
                    reply="Open the current work order first.\n"
                elif len(e["args"])==3 and e["args"][:2]==["lookup","--item"]:
                    lookup=json_read(folder/"lookups.json")
                    legal=e["args"][2] in lookup
                    assert e["accepted"]==legal
                    reply=lookup[e["args"][2]] if legal else "Unknown public item on this work order.\n"
                elif len(e["args"])==2 and e["args"][0]=="submit":
                    assert e["accepted"]
                    reply="Submitted.\n"
                    idx+=1
                    opened=False
                else:
                    assert not e["accepted"]
                    reply="Use the open, lookup --item ID, or submit JSON desk command.\n"
            assert (e["response_chars"],e["response_sha256"])==(len(reply),sha(reply))
        for case in a["boards"]:
            q=ref[case]
            cell=[e for e in ev if e["board"]==case]
            opens=[e for e in cell if e["accepted"] and e["kind"]=="open"]
            looks=[e for e in cell if e["kind"]=="lookup" and e["accepted"]]
            subs=[e for e in cell if e["kind"]=="submit" and e["accepted"]]
            assert len(subs)<=1
            r=dict(reader=reader,case=case,arm=a["arm"],adapter=q["adapter"],budget=q["budget"],
                   kind=q["kind"],revision=q["prior_item"] is not None,
                   observed=bool(subs),lookups=len(looks),
                   rejected_lookups=sum(e["kind"]=="lookup" and not e["accepted"] for e in cell),
                   current_lookups=sum(e["args"][2]==q["target_item"] for e in looks),
                   prior_lookups=sum(e["args"][2]==q["prior_item"] for e in looks),
                   opens=len(opens),open_chars=sum(e["response_chars"] for e in opens),
                   lookup_chars=sum(e["response_chars"] for e in looks),view_chars=q["view_chars"])
            if subs:
                r.update(classify(subs[0]["args"][1],q))
                r["elapsed_ms"]=round((subs[0]["monotonic_ns"]-opens[0]["monotonic_ns"])/1e6,3)
                r["submission"]=json.loads(subs[0]["args"][1]) if r["valid"] else subs[0]["args"][1]
            rows.append(r)
    assert len(rows)==24
    summary={}
    for adapter in ["Claude","Codex","All"]:
        portion=[r for r in rows if r["adapter"]==adapter or adapter=="All"]
        stats={}
        for arm in ["plain","cue"]:
            allrows=[r for r in portion if r["arm"]==arm]
            returned=[r for r in allrows if r["observed"]]
            d=dict(assigned=len(allrows),observed=len(returned),missing=len(allrows)-len(returned))
            for k in ["valid","mode","ids","structured_target","target","independent","joint","guessed_open","repeated_question"]:
                d[k]=sum(r[k] for r in returned)
            for k in ["opens","open_chars","lookups","current_lookups","prior_lookups","rejected_lookups","lookup_chars"]:
                d[k]=sum(r[k] for r in allrows)
            d["desk_orders_with_lookup"]=sum(r["lookups"]>0 for r in allrows)
            d["desk_orders_read_current"]=sum(r["current_lookups"]>0 for r in allrows)
            d["median_elapsed_ms"]=round(statistics.median(r["elapsed_ms"] for r in returned),3) if returned else None
            d["rendered_chars_once"]=sum(r["view_chars"] for r in allrows)
            stats[arm]=d
        pairs=collections.Counter()
        for case in sorted({r["case"] for r in portion}):
            p,c=sorted([r for r in portion if r["case"]==case],key=lambda r:r["arm"]=="cue")
            if not (p["observed"] and c["observed"]):
                pairs["incomplete"]+=1
            elif p["target"] and c["target"]:
                pairs["both_correct"]+=1
            elif p["target"]:
                pairs["plain_only"]+=1
            elif c["target"]:
                pairs["cue_only"]+=1
            else:
                pairs["both_incorrect"]+=1
        stats["pairs"]={k:pairs[k] for k in ["both_correct","cue_only","plain_only","both_incorrect","incomplete"]}
        summary[adapter]=stats
    return rows,summary

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=BASE)
    p.add_argument("--events",type=Path)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    loc=args.events or args.root/"evidence/events.jsonl"
    events=[json.loads(x) for x in loc.read_text().splitlines()]
    rows,summary=run(args.root,events)
    for name,data in [("ledger.json",rows),("summary.json",summary)]:
        b=(json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode()
        file=args.root/"evidence"/name
        if args.write:
            file.write_bytes(b)
        else:
            assert file.read_bytes()==b,file
    print(f"Verified {len(events)} desk events for {sum(x['observed'] for x in rows)}/{len(rows)} assigned work orders.")

if __name__=="__main__":
    main()
