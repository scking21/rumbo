"""Regenerate actions before passing keys to the scorer. Standard library only."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median

from retrieve import METHODS, digest, records, retrieve, transcript_refs

BASE = Path(__file__).resolve().parent
E = BASE / "evidence"
D = BASE / "design"


def load(p):
    return json.loads(p.read_text())


def save(p, obj):
    text = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    if p.exists() and p.read_text() != text:
        raise ValueError(f"Sealed artifact differs: {p.name}")
    if not p.exists():
        p.write_text(text)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def freeze():
    paths = [D / "PROTOCOL.md", D / "author-brief.md", BASE / "retrieve.py", BASE / "run.py"]
    return {str(p.relative_to(BASE)):sha(p) for p in paths}


def controls():
    t = [{"role":"assistant","text":"Revise the poster?"},{"role":"user","text":"Yes."},
         {"role":"assistant","text":"Open the lists?"},{"role":"user","text":"Yes."}]
    ref = transcript_refs(t)
    quote = {"source_quote":"Yes."}
    bad = {**ref[1], "prefix":"invalid"}
    other = [{"role":"assistant","text":"Send the report?"},*t[1:]]
    def call(name, turns, method, entry, r):
        value = retrieve(turns, entry, method, r)
        return dict(name=name, target=1, method=method, supplied=r, result=value)
    actions = [
        call("same_quote_first",t,"first_previous_1",quote,None),
        call("same_quote_last",t,"last_previous_1",quote,None),
        call("same_quote_abstain",t,"unique_previous_1",quote,None),
        call("no_literal",t,"first_previous_1",{"source_quote":"No."},None),
        call("missing_receipt",t,"verified_previous_1",quote,None),
        call("altered_receipt",t,"verified_previous_1",quote,bad),
        call("cross_archive",other,"verified_previous_1",quote,ref[1]),
        call("wrong_quote",t,"verified_previous_1",{"source_quote":"No."},ref[1]),
        call("wrong_role",t,"verified_previous_1",{"source_quote":t[0]["text"]},ref[0]),
        call("ordinary_ignores_receipt",t,"first_previous_1",quote,ref[3]),
        call("correct_capture",t,"verified_previous_1",quote,ref[1]),
        call("swapped_valid_same_quote_receipt",t,"verified_previous_1",quote,ref[3]),
    ]
    expected = [(1,None),(3,None),(None,"ambiguous_quote"),(None,"quote_absent"),
                (None,"reference_missing_or_invalid"),(None,"reference_missing_or_invalid"),
                (None,"reference_missing_or_invalid"),(None,"reference_quote_mismatch"),
                (None,"reference_quote_mismatch"),(1,None),(1,None),(3,None)]
    assert [(x["result"]["anchor"],x["result"]["fallback"]) for x in actions] == expected
    return actions


def actions(transcripts):
    assert len(transcripts) == 8
    result = []
    for turns in transcripts:
        assert all(set(t)=={"role","text"} and t["role"] in ("user","assistant")
                   and isinstance(t["text"],str) and t["text"].strip() for t in turns)
        captures = records(turns)
        assert len(captures)==2, "Each transcript must contain exactly two automatically eligible replies"
        evidence = []
        for position, record, receipt in captures:
            traces = {name:retrieve(turns,record,name,receipt if method=="verified" else None)
                      for name,(method,_) in METHODS.items()}
            evidence.append(dict(capture_position=position, record=record, receipt=receipt, methods=traces))
        result.append(dict(transcript_digest=digest(turns),captures=evidence))
    return result


def grouped(rows):
    score = {}
    for method in METHODS:
        selected = [r for r in rows if r["method"] == method]
        if not selected:
            continue
        lengths = [r["chars"] for r in selected]
        labels = ("fact_available","complete_context","wrong_anchor","wrong_context","competing_exposed","fallback")
        score[method] = dict(n=len(selected), **{k:sum(bool(r[k]) for r in selected) for k in labels},
                            fallback_reasons=dict(Counter(r["fallback"] for r in selected if r["fallback"])),
                            median_chars=median(lengths),max_chars=max(lengths), total_chars=sum(lengths))
    return score


def score(transcripts, sealed, keys):
    assert len(keys)==len(sealed)==len(transcripts)
    data = []
    audit = []
    for ci,(turns,logged,bank) in enumerate(zip(transcripts,sealed,keys)):
        cap=logged["captures"]
        assert len(bank)==len(cap)==2
        by_pos={k["target"]:k for k in bank}
        assert set(by_pos)=={c["capture_position"] for c in cap}
        duplicate = cap[0]["record"] == cap[1]["record"]
        for c in cap:
            i = c["capture_position"]
            k = by_pos[i]
            assert c["record"]["source_quote"]==turns[i]["text"]==k["quote"]
            assert all(isinstance(k[a],str) and k[a].strip() for a in ("fact_question","fact_answer","context_question","context_answer"))
            needed, rivals = set(k["needed"]),set(k["competing"])
            assert needed and all(type(x) is int and 0<=x<i for x in needed)
            assert not (needed & rivals) and i not in rivals
            assert all(type(x) is int and 0<=x<len(turns) for x in rivals)
            distance = max(i-x for x in needed)
            band = "one" if distance==1 else "two_to_three" if distance<=3 else "four_or_more"
            alias=f"C{ci+1:02d}-T{i+1:02d}"
            audit.append(dict(id=alias,turns=turns,target_position=i,fact_question=k["fact_question"],context_question=k["context_question"]))
            for method,shown in c["methods"].items():
                positions = set(shown["positions"])
                wrong = shown["anchor"] is not None and shown["anchor"]!=i
                data.append(dict(id=alias,method=method,repeated=duplicate,distance=distance,distance_band=band,
                                 fact_available=shown["record"]["source_quote"]==k["quote"],
                                 complete_context=shown["anchor"]==i and needed.issubset(positions),
                                 wrong_anchor=wrong,wrong_context=wrong and len(positions)>1,
                                 competing_exposed=bool(rivals & positions),fallback=shown["fallback"],
                                 chars=sum(len(t["text"]) for t in shown["excerpt"])))
    categories={"all":grouped(data)}
    for dim in ("repeated","distance_band"):
        for val in sorted({r[dim] for r in data}):
            categories[f"{dim}={val}"]=grouped([r for r in data if r[dim]==val])
    return data,categories,audit


def main():
    p=argparse.ArgumentParser()
    p.add_argument("stage",choices=["freeze","capture","score","replay"])
    stage=p.parse_args().stage
    if stage=="freeze":
        save(D/"controls.json",controls())
        save(D/"freeze.json",{**freeze(),"design/controls.json":sha(D/"controls.json")})
        return
    assert load(D/"freeze.json")=={**freeze(),"design/controls.json":sha(D/"controls.json")}
    assert load(D/"controls.json")==controls()
    turns=load(E/"transcripts.json")
    observed=actions(turns)
    if stage=="capture":
        save(E/"actions.json",observed)
        save(E/"capture-seal.json",{name:sha(E/name) for name in ("transcripts.json","actions.json")})
        return
    assert load(E/"capture-seal.json")=={name:sha(E/name) for name in ("transcripts.json","actions.json")}
    assert observed==load(E/"actions.json")
    rows,summary,audit=score(turns,observed,load(E/"keys.json"))
    for name,value in (("rows.json",rows),("summary.json",summary),("audit-packet.json",audit)):
        if stage=="score":
            save(E/name,value)
        else:
            assert load(E/name)==value
    print(f"Verified {len(rows)} retrieval actions on {len(audit)} captured replies and {len(controls())} control actions.")


if __name__=="__main__":
    main()
