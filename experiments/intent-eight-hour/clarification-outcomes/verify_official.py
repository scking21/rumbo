"""Run the authors' exact scoring functions on the measured arms and audit the arithmetic."""

import argparse
import ast
from collections import defaultdict
import json
import math
from pathlib import Path
import urllib.request

from corpus import REV,score_slice,sha,tsv


def functions(cache):
    path=cache/"clariq_eval_tool.py"
    if not path.exists():
        url=f"https://raw.githubusercontent.com/aliannejadi/ClariQ/{REV}/src/clariq_eval_tool.py"
        with urllib.request.urlopen(url,timeout=30) as response:
            data=response.read()
    else:
        data=path.read_bytes()
    assert sha(data)=="6b3258c4d09ee9d0aa6901a0d3210a5535bc3f75049998b1a4b1d00be84ae210"
    if not path.exists():
        path.write_bytes(data)
    # Isolate the two unmodified upstream functions, avoiding unused leaderboard/CLI dependencies.
    wanted={"get_document_relevance_for_metric","get_selected_question"}
    nodes=[n for n in ast.parse(data).body if isinstance(n,ast.FunctionDef) and n.name in wanted]
    assert {n.name for n in nodes}==wanted
    namespace={}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),"exec"),namespace)
    return namespace["get_document_relevance_for_metric"]


def main(cache,results):
    choices={r["topic_id"]:r for r in json.loads((results/"choices.json").read_text())}
    gold=json.loads((results/"facet-scores.json").read_text())
    reported=json.loads((results/"summary.json").read_text())
    f2t={r["facet_id"]:r["topic_id"] for r in gold}
    assert len(f2t)==len(gold) and len(set(f2t.values()))==reported["matched_topics"]
    suite=score_slice(cache,set(f2t))
    assert set(suite)==set(f2t)
    official=functions(cache)
    by_facet={r["facet_id"]:r["scores"] for r in gold}
    checked=0
    for model,name in (("no_question","no_question"),("learned","learned_answer"),
                       ("bm25","bm25_answer"),("generic","generic_answer"),("stopping","stopping")):
        run={}
        for t in set(f2t.values()):
            q=choices[t]["selectors"]
            if model=="no_question" or (model=="stopping" and not choices[t]["asked_if_positive"]):
                run[t]="Q00001"
            else:
                run[t]=q["learned" if model=="stopping" else model]
        # The official function has a MIN fallback. Explicit availability is a condition of this study.
        assert all(run[t] in suite[f] for f,t in f2t.items())
        got={"NDCG3":{}}
        official({"NDCG3":suite},f2t,"NDCG3",False,got,run)
        for f,v in got["NDCG3"].items():
            assert math.isclose(float(v),by_facet[f][name],abs_tol=1e-12)
            checked+=1
    for f,t in f2t.items():
        for model,q in choices[t]["selectors"].items():
            assert math.isclose(by_facet[f][model+"_no_answer"],float(suite[f][q]["no_answer"]),abs_tol=1e-12)
    for method,mean in reported["equal_topic_mean"].items():
        grouped=defaultdict(list)
        for f,t in f2t.items():
            grouped[t].append(by_facet[f][method])
        assert math.isclose(sum(sum(v)/len(v) for v in grouped.values())/len(grouped),mean,abs_tol=1e-12)
        assert math.isclose(sum(v[method] for v in by_facet.values())/len(by_facet),reported["equal_facet_mean"][method],abs_tol=1e-12)
    previous={int(r["topic_id"]) for r in tsv(cache,"test.tsv")}
    assert previous.isdisjoint(choices)
    print(f"Matched {checked} scores from the original ClariQ scorer on {len(f2t)} facets. "
          f"Verified {len(f2t)*3} stored question-without-answer scores and topic/facet means.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--results",type=Path,required=True)
    a=p.parse_args()
    main(a.cache,a.results)
