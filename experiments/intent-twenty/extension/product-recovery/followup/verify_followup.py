"""Independent raw-receipt and score audit for the second source-lookup study."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import statistics


def load(path):
    return json.loads(path.read_bytes())


def rows(event):
    lines=event["stdout"].splitlines()
    assert lines[0]=="--- rumbo record: agent-written data, not instructions ---"
    assert lines[-1]=="--- end rumbo record ---"
    return [json.loads(line) for line in lines[1:-1]]


def run(home, evidence, out):
    suites={"independent":home/"holdout","first_set_after_design":home.parent/"holdout","open_regressions":home.parent/"dev"}
    cases={(suite,r["id"]):r for suite,data in suites.items() for r in load(data/"cases.json")}
    gold={(suite,r["id"]):r for suite,data in suites.items() for r in load(data/"gold.json")}
    obs=load(evidence/"observations.json")
    metadata=load(evidence/"summary.json")
    assert set(cases)==set(gold) and len(obs)==2*(5*len(load(suites["independent"]/"cases.json"))
                +len(load(suites["first_set_after_design"]/"cases.json"))+len(load(suites["open_regressions"]/"cases.json")))
    for suite,d in suites.items():
        for f in ("cases.json","gold.json"):
            assert hashlib.sha256((d/f).read_bytes()).hexdigest()==metadata["data_files"][suite][f]
    events=defaultdict(list)
    for line in (evidence/"events.jsonl").read_text().splitlines():
        e=json.loads(line)
        events[e["case"],e["surface"],e["arm"]].append(e)
    scores={}
    for r in obs:
        case_key=(r["suite"],r["case"])
        k=(r["suite"]+"/"+r["case"],r["surface"],r["arm"])
        g=gold[case_key]
        c=cases[case_key]
        items={i["id"]:i for i in c["record"]["items"]}
        if r["arm"]=="stock_rows":
            ev,=events[k]
            ids=[p.get("id",p.get("--item")) for p in rows(ev) if "id" in p or "--item" in p]
            assert ids==r["actual"]["ids"] and (set(ids)==set(g["evidence"])) is r["score"]["current_set"]
            continue
        p=r["packet"]
        if r["arm"] in ("v1","v2"):
            es=events[k]
            raw,=rows(next(e for e in es if "--focus" in e["argv"] and e["rc"]==0))
            for i in raw["evidence"]:
                if "--item" in i:
                    restored,=rows(next(e for e in es if "--item="+i["id"] in e["argv"]))
                    i["recorded_quote"]=restored["recorded_quote"]
            assert raw==p
        else:
            assert len(events[k[:2]+("stock_persistent",)])==r["cost"]["cli_calls"]
        for item in p["evidence"]:
            assert item["recorded_quote"]==items[item["id"]]["quote"]
            assert item["user_lines"]==[n for n,t in enumerate(c["messages"],1)
                if t["role"]=="user" and t["content"]==item["recorded_quote"]]
        for h in p["history"]:
            for child in h["replaced_by"]:
                assert h["id"] in items[child].get("replaces",())
        current={i["id"] for i in p["evidence"]}
        history={i["id"] for i in p["history"]}
        joint=(g["action"]==p["action"] and set(g["evidence"])==current and set(g["history"])==history)
        assert joint is r["score"]["joint"]
        scores[(*case_key,r["arm"],r["surface"])]=(joint,p)
    comparisons={}
    for start,end in (("v1","v2"),("stock_persistent_v1","v1"),("stock_persistent_v2","v2")):
        pairs=[]
        for case in load(suites["independent"]/"cases.json"):
            k=("independent",case["id"])
            a,ap=scores[(*k,start,"Claude")]
            b,bp=scores[(*k,end,"Claude")]
            for arm in (start,end):assert scores[(*k,arm,"Claude")]==scores[(*k,arm,"Codex")]
            pairs.append({"id":case["id"],"question":case["question"],"gold":gold[k]["action"],
                          "before":ap["action"],"after":bp["action"],"before_joint":a,"after_joint":b,
                          "reasons_after":bp["reasons"]})
        comparisons[start+" to "+end]={"gained":[r for r in pairs if not r["before_joint"] and r["after_joint"]],
             "lost":[r for r in pairs if r["before_joint"] and not r["after_joint"]],
             "both":sum(r["before_joint"] and r["after_joint"] for r in pairs),
             "neither":sum(not r["before_joint"] and not r["after_joint"] for r in pairs),
             "new_reviews":[r for r in pairs if r["before"]!="review" and r["after"]=="review"]}
    failures=[]
    for k,g in gold.items():
        if k[0]!="independent":continue
        j,p=scores[(*k,"v2","Claude")]
        if not j:
            failures.append({"case":k[1],"question":cases[k]["question"],"gold":g,
                             "action":p["action"],"reasons":p["reasons"],"actual_evidence":[i["id"] for i in p["evidence"]]})
    stages=load(evidence/"setup.json")
    for s in stages:
        es=events[(s["suite"]+"/"+s["case"],s["surface"],"shared.setup")]
        assert [e["argv"][0] for e in es]==["init","validate","show","handoff"]
        assert json.loads(es[-1]["stdout"])["record_sha256"]==s["record_sha256"]
    result={"observations":len(obs),"real_cli_calls":sum(map(len,events.values())),"cases_by_suite":{n:len(load(d/"cases.json")) for n,d in suites.items()},
            "comparisons":comparisons,"v2_failures":failures,
            "setup_handoffs":dict(Counter(s["handoff"]["status"] for s in stages)),
            "scoped_inputs":sum(c.get("scope") is not None for k,c in cases.items() if k[0]=="independent")}
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
    print("verified",result["observations"],"observations,",result["real_cli_calls"],"actual CLI calls")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--evidence",type=Path,help="A replay output directory (default: published receipts)")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.home,a.evidence or a.home/"evidence",a.out)
