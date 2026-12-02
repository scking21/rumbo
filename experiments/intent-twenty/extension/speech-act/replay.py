"""Score sealed inputs, policies and native responses. Python standard library only."""
import argparse
import hashlib
import itertools
import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import gate
import source_experiment as original
from desks import allocate

ROOT=Path(__file__).resolve().parent

def jsonfile(name):
    return json.loads((ROOT/name).read_text())

def jsonlines(name):
    return [json.loads(line) for line in (ROOT/name).read_text().splitlines()]

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify_inputs():
    for receipt in ["gate-freeze.json","reader-freeze.json"]:
        for name,digest in jsonfile(receipt)["files"].items():
            assert sha((ROOT/name).read_bytes())==digest, f"changed {name}"
    for line in (ROOT/"receipt.sha256").read_text().splitlines():
        if line and not line.startswith("#"):
            digest,name=line.split()
            assert sha((ROOT/name).read_bytes())==digest, f"changed {name}"

def table(systems):
    metrics=("correct","supported_action","justified_ask","unnecessary_questions","unsupported_actions",
             "unsupported_when_ask","wrong_queue_when_action","source_eligible","source_correct")
    return {"count":0, "expected_questions":0, "systems":{s:dict.fromkeys(metrics,0) for s in systems},
            "paired":{f"{a}_vs_{b}":dict.fromkeys(("both_correct","left_only","right_only","both_wrong"),0)
                      for a,b in itertools.combinations(systems,2)}}

def score(group, gold, sources, answers):
    group["count"]+=1
    group["expected_questions"]+=int(gold==original.ASK)
    right={}
    for policy,ans in answers.items():
        d=group["systems"][policy]
        right[policy]=ans.action==gold
        if right[policy]:
            d["correct"]+=1
            d["justified_ask" if ans.action==original.ASK else "supported_action"]+=1
        elif ans.action==original.ASK:
            d["unnecessary_questions"]+=1
        else:
            d["unsupported_actions"]+=1
            d["unsupported_when_ask" if gold==original.ASK else "wrong_queue_when_action"]+=1
        if sources is not None and gold!=original.ASK:
            d["source_eligible"]+=1
            d["source_correct"]+=int(right[policy] and ans.sources==sources)
    for a,b in itertools.combinations(answers,2):
        cell= ("both_correct" if right[b] else "left_only") if right[a] else (
               "right_only" if right[b] else "both_wrong")
        group["paired"][f"{a}_vs_{b}"][cell]+=1

def hand():
    rows=jsonlines("cases.jsonl")
    key={r["id"]:r for r in jsonlines("gold.jsonl")}
    assert len(rows)==len(key)==24
    desks=allocate(rows)
    predictions={}
    for group,entries in desks.items():
        displayed=[{"token":token,**public} for token,_,public in entries]
        assert displayed==jsonlines(f"desk-{group}.jsonl"), f"changed public reader desk {group}"
        records={r["token"]:r for r in jsonlines(f"{group}-answers.jsonl")}
        assert {token for token,_,_ in entries}==set(records)
        for token,case,_ in entries:
            assert case not in predictions
            predictions[case]=(group,records[token])
    stats=table((*gate.SYSTEMS,"native"))
    by_desk={d:table(("native",)) for d in desks}
    ledger=[]
    pairs={}
    for row in rows:
        pairs.setdefault(row["pair"],[]).append(row)
        case=row["id"]
        label=key[case]
        notes=tuple(original.Note(f"N{i+101}",i+1,n["project"],n["speaker"],n["text"])
                    for i,n in enumerate(row["notes"]))
        catalog=tuple(sorted({n.project for n in notes}|{row["project"]}))
        v=original.View(row["owner"],40,catalog,row["project"],"draft",row["question"],(),notes)
        guesses=gate.decisions(v)
        desk,response=predictions[case]
        assert response["action"] in (*original.QUEUES,original.ASK)
        guesses["native"]=original.Answer(response["action"])
        score(stats,label["action"],None,guesses)
        score(by_desk[desk],label["action"],None,{"native":guesses["native"]})
        ledger.append({"id":case,"pair":row["pair"],"member":row["member"],"desk":desk,"gold":label["action"],
                       "native_token":response["token"],"decisions":{s:asdict(a) for s,a in guesses.items()}})
    for a,b in pairs.values():
        assert a["owner"]==b["owner"] and a["project"]==b["project"] and a["question"]==b["question"]
        assert len(a["notes"])==len(b["notes"])
        diff=sum(n1[k]!=n2[k] for n1,n2 in zip(a["notes"],b["notes"]) for k in n1)
        assert diff==1 and key[a["id"]]["action"]!=key[b["id"]]["action"]
        assert predictions[a["id"]][0]!=predictions[b["id"]][0]
    pair_scores={}
    for system in (*gate.SYSTEMS,"native"):
        successes=Counter()
        for row in ledger:
            successes[row["pair"]]+=int(row["decisions"][system]["action"]==row["gold"])
        pair_scores[system]={str(i):sum(n==i for n in successes.values()) for i in range(3)}
    return {"stats":stats,"by_native_desk":by_desk,"correct_members_per_pair":pair_scores,"ledger":ledger}

def generated():
    settings=jsonfile("registration.json")["generated_regression"]
    results={}
    for panel in ("previous_development_seeds","fresh_seeds"):
        grand=table(gate.SYSTEMS)
        families={f:table(gate.SYSTEMS) for f in original.FAMILIES}
        seeds={}
        adoption_transitions=Counter()
        action_transitions=Counter()
        examples={}
        digest=hashlib.sha256()
        for seed in settings[panel]:
            seed_result=table(gate.SYSTEMS)
            for i in range(settings["count_per_seed"]):
                family,v,records,current=original.make_case(seed,i)
                gold=original.oracle(v,records,current)
                guesses=gate.decisions(v)
                for group in [grand,families[family],seed_result]:
                    score(group,gold.action,gold.sources,guesses)
                base=guesses["original"]
                new=guesses["gated"]
                action_transitions["same" if base.action==new.action else "changed"]+=1
                adoption_transitions["same" if base==new else "changed"]+=1
                if base!=new and family not in examples:
                    examples[family]={"seed":seed,"index":i,"gold":asdict(gold),"original":asdict(base),"gated":asdict(new)}
                row=[seed,i,family,gold.action,gold.sources,[(g.action,g.sources) for g in guesses.values()]]
                digest.update((json.dumps(row,separators=(",",":"))+"\n").encode())
            seeds[str(seed)]=seed_result
        results[panel]={"overall":grand,"by_family":families,"by_seed":seeds,"ledger_digest":digest.hexdigest(),
                        "original_gated_action_comparison":dict(action_transitions),
                        "original_gated_action_and_sources_comparison":dict(adoption_transitions),
                        "first_difference_by_family":examples}
    return results

def known_probe():
    r=jsonfile("counterexample.json")
    orig=original.Note(**r["note"])
    cases={}
    for speaker in (orig.speaker,r["requester"]):
        note=replace(orig,speaker=speaker)
        v=original.View(r["requester"],r["today"],(r["project"],),r["project"],"draft",r["request"],(),(note,))
        decisions=gate.decisions(v)
        prev=r["original_audit_observation"]["action_by_note_speaker"][speaker]["recent"]
        assert decisions["original"].action==prev["action"] and list(decisions["original"].sources)==prev["sources"]
        cases[speaker]={k:asdict(v) for k,v in decisions.items()}
    return {"expected":r["expected"],"by_speaker":cases}

def result():
    verify_inputs()
    return {"counterexample_replay":known_probe(),"hand":hand(),"generated":generated()}

if __name__=="__main__":
    opt=argparse.ArgumentParser()
    opt.add_argument("--verify",action="store_true",help="compare recomputed bytes against scores.json")
    args=opt.parse_args()
    data=(json.dumps(result(),indent=2,sort_keys=True)+"\n").encode()
    if args.verify:
        assert data==(ROOT/"scores.json").read_bytes()
        print("Verified registered hashes, 24 hand decisions, two probe variants, and 14,400 generated histories.")
        print("scores.json  "+sha(data))
    else:
        print(data.decode(),end="")
