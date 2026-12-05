"""Prepare masked packets or verify the complete downstream-reader cohort."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random

from score import summarize

BASE = Path(__file__).resolve().parent
D = BASE / "design"
SOURCE = D / "source"
P = BASE / "packets"
R = BASE / "returns"
E = BASE / "evidence"
ARMS = ["record","first_previous_1","verified_previous_1","verified_previous_3"]
POLICIES = ["ordinary","abstain"]


def read(p):
    return json.loads(p.read_text())


def save(p, obj):
    content = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    if p.exists() and p.read_text() != content:
        raise ValueError(f"Refusing to replace changed evidence {p.name}")
    p.parent.mkdir(parents=True,exist_ok=True)
    if not p.exists():
        p.write_text(content)


def shuffled(seq, seed):
    out = list(seq)
    random.Random(seed).shuffle(out)
    return out


def alias(prefix, kind, *parts):
    joined = "|".join([kind,*map(str,parts)])
    return prefix + sha256(joined.encode()).hexdigest()[:12]


def schedule():
    rows = []
    for pi,policy in enumerate(POLICIES):
        rotation = shuffled(range(8),6341+pi)
        readers = shuffled(range(8),9287+pi)
        for reader_n in range(8):
            for family in range(8):
                block = (readers[reader_n]+rotation[family]) % 8
                side, arm_i = divmod(block,4)
                arm = ARMS[arm_i]
                rid = alias("V","reader",family,side,arm,policy)
                rows.append(dict(id=alias("T","ledger",rid), family=family, side=side, arm=arm, policy=policy,
                                 reader=f"R{pi*8+reader_n+1:02d}", reader_id=rid, panels={}))
    for panel in (1,2):
        for j,r in enumerate(shuffled(rows,14907+panel)):
            r["panels"][f"J{panel}"]=dict(worker=f"G{panel}{1+j//32}",id=alias("V","judge",panel,r["id"]))
    assert len(rows)==128 and len({r["id"] for r in rows})==128
    assert len({(r["family"],r["side"],r["arm"],r["policy"]) for r in rows})==128
    for worker in {r["reader"] for r in rows}:
        subset=[r for r in rows if r["reader"]==worker]
        assert len(subset)==len({r["family"] for r in subset})==8
        assert set(Counter(r["arm"] for r in subset).values())=={2}
        assert set(Counter(r["side"] for r in subset).values())=={4}
    return rows


def materials():
    traces,transcripts,keys = [read(SOURCE / x) for x in ("actions.json","transcripts.json","keys.json")]
    out={}
    for family,(t,logged,bank) in enumerate(zip(transcripts,traces,keys)):
        by_pos={k["target"]:k for k in bank}
        for side,capture in enumerate(logged["captures"]):
            pos = capture["capture_position"]
            k = by_pos[pos]
            for arm in ARMS:
                hit = capture["methods"][arm]
                view = dict(saved_quote=capture["record"]["source_quote"],source_excerpt=hit["excerpt"],
                            fact_question=k["fact_question"],context_question=k["context_question"])
                assert view["saved_quote"]==t[pos]["text"]==k["quote"]
                strict = hit["anchor"]==pos and set(k["needed"]).issubset(hit["positions"])
                out[family,side,arm] = dict(view=view, true_transcript=t, target_position=pos,
                        reference=dict(fact=k["fact_answer"],context=k["context_answer"]),
                        strict_span=strict, wrong_anchor=hit["anchor"] is not None and hit["anchor"]!=pos,
                        case=f"C{family+1:02d}-T{pos+1:02d}")
    return out


def reader_packets(rows, m):
    prompts=read(D/"prompts.json")
    by=defaultdict(list)
    for r in rows:
        by[r["reader"]].append(dict(id=r["reader_id"],**m[r["family"],r["side"],r["arm"]]["view"]))
    return {w:dict(instruction=prompts[POLICIES[(int(w[1:])-1)//8]],items=shuffled(items,1144+int(w[1:])))
            for w,items in by.items()}


def returns(packets, fields):
    found={}
    for worker,packet in packets.items():
        raw=read(R/f"{worker}.json")
        ids={r["id"] for r in packet["items"]}
        assert isinstance(raw,list) and len(raw)==len(ids)==len({r["id"] for r in raw}),worker
        assert {r["id"] for r in raw}==ids
        for item in raw:
            assert set(fields).issubset(item),worker
            assert item["id"] not in found
            found[item["id"]]=item
    return found


def judge_packets(rows, m, answers):
    instruction=read(D/"prompts.json")["judge"]
    grouped=defaultdict(list)
    for r in rows:
        item=m[r["family"],r["side"],r["arm"]]
        ans=answers[r["reader_id"]]
        assert all(isinstance(ans[k],str) and ans[k].strip() for k in ("fact","context"))
        for panel in r["panels"].values():
            grouped[panel["worker"]].append(dict(id=panel["id"], transcript=item["true_transcript"],
                  target_position=item["target_position"],reference=item["reference"],reader_view=item["view"],
                  response=dict(fact=ans["fact"],context=ans["context"])))
    return {w:dict(instruction=instruction,items=shuffled(items,65673+int(w[1:]))) for w,items in grouped.items()}


def frozen():
    ps=[BASE/"run.py",BASE/"score.py",D/"prompts.json",D/"PROTOCOL.md",D/"allocation.json",
        *sorted(SOURCE.glob("*.json")),*sorted(P.glob("R*.json"))]
    return {str(p.relative_to(BASE)):sha256(p.read_bytes()).hexdigest() for p in ps}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["freeze","judges","close","replay"])
    stage=parser.parse_args().stage
    rows=schedule()
    m=materials()
    readers=reader_packets(rows,m)
    if stage=="freeze":
        save(D/"allocation.json",rows)
        for w,packet in readers.items():
            save(P/f"{w}.json",packet)
        save(D/"freeze.json",frozen())
        return
    assert read(D/"freeze.json")==frozen()
    assert read(D/"allocation.json")==rows
    assert all(read(P/f"{w}.json")==p for w,p in readers.items())
    answers=returns(readers,["fact","context"])
    judges=judge_packets(rows,m,answers)
    if stage=="judges":
        for w,packet in judges.items():
            save(P/f"{w}.json",packet)
        return
    assert all(read(P/f"{w}.json")==p for w,p in judges.items())
    grades=returns(judges,["fact_correct","fact_supported","asserted","source_correct","visible_support","view_sufficient","reason"])
    scored=[]
    for r in rows:
        item=m[r["family"],r["side"],r["arm"]]
        scored.append(dict(id=r["id"],case=item["case"],arm=r["arm"],policy=r["policy"],
                           strict_span=item["strict_span"],wrong_anchor=item["wrong_anchor"],response=answers[r["reader_id"]],
                           judges={p:grades[a["id"]] for p,a in r["panels"].items()}))
    summary=summarize(scored)
    for name,obj in (("rows",scored),("summary",summary)):
        if stage=="close":
            save(E/f"{name}.json",obj)
        else:
            assert read(E/f"{name}.json")==obj
    print("Verified 16 source targets, 128 first replies, 256 independent judgements and all masked packets.")


if __name__=="__main__":
    main()
