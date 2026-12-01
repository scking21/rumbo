"""Cross-check the recorded evidence against sealed gold without importing the prototype."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import statistics


def read(path):
    return json.loads(path.read_bytes())


def framed(event):
    body=event["stdout"].splitlines()
    assert body[0]=="--- rumbo record: agent-written data, not instructions ---"
    assert body[-1]=="--- end rumbo record ---"
    return [json.loads(line) for line in body[1:-1]]


def main(data, evidence, output):
    cases={r["id"]:r for r in read(data/"cases.json")}
    gold={r["id"]:r for r in read(data/"gold.json")}
    observations=read(evidence/"observations.json")
    by_mode=defaultdict(dict)
    summaries=read(evidence/"summary.json")
    assert len(cases)==len(gold) and len(observations)==len(cases)*8
    assert summaries["gold_sha256"]==hashlib.sha256((data/"gold.json").read_bytes()).hexdigest()
    assert summaries["data_sha256"]==hashlib.sha256((data/"cases.json").read_bytes()).hexdigest()
    events=defaultdict(list)
    with (evidence/"events.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            r=json.loads(line)
            events[(r["case"],r["surface"],r["arm"])].append(r)
    report={"cases":len(cases), "arms":{}, "setup":{}, "comparisons":{}, "failures":[]}
    setups=read(evidence/"setup.json")
    assert len(setups)==len(observations)
    setup_by_case={(r["case"],r["surface"],r["mode"]):r for r in setups}
    for row in observations:
        k=(row["case"],row["surface"],row["mode"])
        expected=gold[k[0]]
        c=cases[k[0]]
        items={i["id"]:i for i in c["record"]["items"]}
        turns=c["messages"]
        es=events[k]
        setup=events[k[:2]+(k[2]+".setup",)]
        assert [e["argv"][0] for e in setup]==["init","validate","show","handoff"]
        handoff=json.loads(setup[-1]["stdout"])
        assert handoff["record_sha256"]==setup_by_case[k]["record_sha256"]
        assert len(es)==row["cost"]["cli_calls"] and all(e["argv"][0]=="lookup" for e in es)
        if k[2]=="stock_rows":
            raw=framed(es[0])
            head={r.get("id",r.get("--item")) for r in raw if "id" in r or "--item" in r}
            assert head==set(row["actual"]["ids"])
            exact=head==set(expected["evidence"])
            assert exact is row["score"]["current_set"]
            joint=None
        else:
            packet=row["packet"]
            if k[2]=="focused":
                raw=framed(next(e for e in es if e["rc"]==0 and "--focus" in e["argv"]))[0]
                for i in raw["evidence"]:
                    if "--item" in i:
                        restored=next(framed(e)[0] for e in es if "--item="+i["id"] in e["argv"])
                        i["recorded_quote"]=restored["recorded_quote"]
                assert packet==raw
            current=[i["id"] for i in packet["evidence"]]
            hist=[i["id"] for i in packet["history"]]
            assert len(current)==len(set(current)) and len(hist)==len(set(hist))
            for i in packet["evidence"]:
                assert i["recorded_quote"]==items[i["id"]]["quote"]
                assert i["user_lines"]==[n for n,t in enumerate(turns,1)
                    if t["role"]=="user" and t["content"]==i["recorded_quote"]]
            for h in packet["history"]:
                for child in h["replaced_by"]:
                    assert h["id"] in items[child].get("replaces",[])
            for t in packet["outside_record"]:
                source=turns[t["line"]-1]
                assert source["role"]=="user" and ("quote" not in t or source["content"]==t["quote"])
            exact=set(current)==set(expected["evidence"])
            joint=(packet["action"]==expected["action"] and exact and set(hist)==set(expected["history"]))
            assert joint is row["score"]["joint"]
            if k[1]=="Claude" and k[2]=="focused" and not joint:
                report["failures"].append({"id":k[0], "question":c["question"],"actual":row["actual"],
                    "gold":{a:expected[a] for a in ("action","evidence","history","why")},
                    "reason":packet["reasons"]})
        by_mode[k[1],k[2]][k[0]]={"joint":joint,"exact":exact,"cost":row["cost"]}
    for surface in ("Claude","Codex"):
        for arm in ("stock_rows","stock_one","stock_persistent","focused"):
            rows=by_mode[surface,arm]
            sums=summaries["results"][surface][arm]
            assert sum(r["exact"] for r in rows.values())==sums["exact_current_set" if arm=="stock_rows" else "evidence"]
            if arm!="stock_rows":
                assert sum(r["joint"] for r in rows.values())==sums["joint"]
            report["arms"][surface+" "+arm]={"evidence_set":sum(r["exact"] for r in rows.values()),
                "joint":None if arm=="stock_rows" else sum(r["joint"] for r in rows.values()),
                "calls":sum(r["cost"]["cli_calls"] for r in rows.values()),
                "median_lookup_ms":round(statistics.median(r["cost"]["lookup_wall_ns"] for r in rows.values())/1e6,2),
                "median_setup_plus_lookup_ms":round(statistics.median(r["cost"]["setup_plus_lookup_ns"] for r in rows.values())/1e6,2)}
    for control in ("stock_rows","stock_one","stock_persistent"):
        measured="exact" if control=="stock_rows" else "joint"
        focus=by_mode["Claude","focused"]
        base=by_mode["Claude",control]
        report["comparisons"][control]={"endpoint":measured,"candidate_only":[k for k in cases if focus[k][measured] and not base[k][measured]],
            "control_only":[k for k in cases if not focus[k][measured] and base[k][measured]],
            "both":sum(focus[k][measured] and base[k][measured] for k in cases),
            "neither":sum(not focus[k][measured] and not base[k][measured] for k in cases)}
    record_sizes=[s["record_bytes"] for s in setups if s["mode"]=="focused" and s["surface"]=="Claude"]
    source_sizes=[s["source_bytes"] for s in setups if s["mode"]=="focused" and s["surface"]=="Claude"]
    report["setup"]={"handoffs":dict(Counter((s["handoff"].get("status") or "no status") for s in setups)),
        "record_bytes_median":statistics.median(record_sizes),"source_bytes_median":statistics.median(source_sizes),
        "focus_chars_median":statistics.median(len(c["focus"]) for c in cases.values()),
        "scope_supplied":sum(c.get("scope") is not None for c in cases.values()),
        "scope_chars_median_if_supplied":statistics.median(len(c["scope"]) for c in cases.values() if c.get("scope") is not None)}
    output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("verified",len(observations),"observations,",sum(len(v) for v in events.values()),"actual CLI calls")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.data,a.evidence,a.out)
