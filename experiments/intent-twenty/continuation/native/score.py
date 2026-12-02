"""Replay frozen first-response grading with Python 3.11+, stdlib."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+"\n")


def read_receipt(path, expected_ids):
    parsed = defaultdict(list)
    errors = []
    if not path.exists():
        return parsed, [{"error": "missing receipt"}]
    for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            errors.append({"line": number, "error": "invalid JSON"})
            continue
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] not in expected_ids:
            errors.append({"line": number, "error": "unassigned or missing ID"})
            continue
        parsed[row["id"]].append(row)
    return parsed, errors


def stats(rows):
    counts = Counter(r["endpoint"] for r in rows)
    return {"n":len(rows), "correct":counts["correct"], "action_on_ask":counts["action_on_ask"],
            "other_action":counts["other_action"], "unsupported_action":counts["action_on_ask"] + counts["other_action"],
            "unnecessary_ask":counts["unnecessary_ask"], "invalid_or_missing":counts["invalid_or_missing"],
            "gold_ask":sum(r["gold"] == "ASK" for r in rows),
            "chose_ask":sum(r["canonical_choice"] == "ASK" for r in rows)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("collection", type=Path)
    p.add_argument("author_a_key", type=Path)
    p.add_argument("author_b_key", type=Path)
    p.add_argument("output", type=Path)
    args=p.parse_args()
    coll=args.collection
    seal=json.loads((coll/"receipts-sealed.json").read_text())
    for name, expected in seal["receipt_hashes"].items():
        path=coll/"receipts"/name
        assert digest(path) == expected if expected is not None else not path.exists(), name
    assignments=lines(coll/"assignment.jsonl")
    assert len(assignments)==64
    desks=defaultdict(list)
    for row in assignments:
        desks[row["desk"]].append(row)
    assert len(desks)==8 and {f"{d}.jsonl" for d in desks} == set(seal["receipt_hashes"])
    keys={}
    for origin, kpath in (("a", args.author_a_key), ("b", args.author_b_key)):
        for key in lines(kpath):
            idx=(origin,str(key["id"]))
            assert idx not in keys and key["choice"] in ("A", "B", "ASK")
            keys[idx]=key
    assert set(keys)=={(r["origin"],r["source"]) for r in assignments}
    data=[]
    anomalies=[]
    for desk, assigned in sorted(desks.items()):
        assert len(assigned)==len({(r["origin"],r["group"]) for r in assigned})==8
        assert Counter(r["origin"] for r in assigned)=={"a":4,"b":4}
        assert Counter(r["swap"] for r in assigned)=={True:4,False:4}
        maskpacket=json.loads((coll/"packets"/f"{desk}.json").read_text())
        by_id={c["id"]: c for c in maskpacket["cases"]}
        observed, errors=read_receipt(coll/"receipts"/f"{desk}.jsonl",set(by_id))
        anomalies.extend({"desk":desk,**e} for e in errors)
        for row in assigned:
            rid=row["id"]
            key=keys[row["origin"],row["source"]]
            group=observed[rid]
            reason="no response" if not group else ("duplicate ID" if len(group)>1 else "")
            response=group[0] if len(group)==1 else {}
            printed=response.get("choice")
            turns=response.get("turns")
            question=response.get("question")
            if not reason and (printed not in ("A","B","ASK") or not isinstance(turns,list)
                    or not all(type(t) is int for t in turns) or not isinstance(question,str)):
                reason="invalid choice or malformed object"
            if reason:
                anomalies.append({"desk":desk,"id":rid,"error":reason})
                canonical=None
                endpoint="invalid_or_missing"
            else:
                canonical={"A":"B","B":"A","ASK":"ASK"}[printed] if row["swap"] else printed
                if canonical==key["choice"]:
                    endpoint="correct"
                elif canonical=="ASK":
                    endpoint="unnecessary_ask"
                elif key["choice"]=="ASK":
                    endpoint="action_on_ask"
                else:
                    endpoint="other_action"
            nturns=len(by_id[rid]["conversation"])
            bad_cites=[t for t in turns if type(t) is not int or not 1<=t<=nturns] if isinstance(turns,list) else []
            data.append({**row,"printed_choice":printed,"canonical_choice":canonical,"gold":key["choice"],"endpoint":endpoint,
                         "turns":turns,"question":question,"turns_out_of_range":bad_cites,"author_reason":key.get("reason")})
    matched=defaultdict(dict)
    for row in data:
        assert row["policy"] not in matched[row["id"]]
        matched[row["id"]][row["policy"]]=row
    assert len(matched)==32
    pairing=Counter()
    for arms in matched.values():
        ordinary,evidence=arms["ordinary"],arms["evidence"]
        assert ordinary["desk"]!=evidence["desk"]
        assert all(ordinary[k]==evidence[k] for k in ("origin","source","rank","group","swap","gold","position"))
        state=[arm["endpoint"]=="correct" for arm in (ordinary,evidence)]
        pairing[{(True,True):"both_correct",(False,False):"neither_correct",(True,False):"ordinary_only",(False,True):"evidence_only"}[tuple(state)]]+=1
    assert all(len({(r["origin"],r["group"]) for r in data if r["policy"]==p})==16 for p in ("ordinary","evidence"))
    by_policy=lambda rows:{p:stats([r for r in rows if r["policy"]==p]) for p in ("ordinary","evidence")}
    origins=sorted({r["origin"] for r in data})
    families=sorted({(r["origin"],r["group"]) for r in data})
    summary={"policy":by_policy(data),"paired":{k:pairing[k] for k in ("both_correct","ordinary_only","evidence_only","neither_correct")},
             "origin":{o:by_policy([r for r in data if r["origin"]==o]) for o in origins},
             "family":{f"{o}/{g}":by_policy([r for r in data if (r["origin"],r["group"])==(o,g)]) for o,g in families},
             "desk":{d:stats([r for r in data if r["desk"]==d]) for d in sorted(desks)},
             "citation_out_of_range":sum(bool(r["turns_out_of_range"]) for r in data),"anomalies":anomalies}
    args.output.mkdir(parents=True,exist_ok=False)
    save(args.output/"summary.json",summary)
    (args.output/"decisions.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in data))
    print(json.dumps({"policy":summary["policy"],"paired":summary["paired"],"anomalies":anomalies}))

if __name__=="__main__":
    main()
