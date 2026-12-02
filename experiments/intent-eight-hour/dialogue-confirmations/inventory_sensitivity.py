"""Repeat all materialized cases with held-out dialogue sources removed from the text lexicon."""

import argparse
from collections import defaultdict
from pathlib import Path
import json

from inputs import prepare,write
from study import build_frame,digest,evaluate_cases,inventory_and_gate,schema,summarize


def restricted(inv,services,pooled):
    result=defaultdict(lambda:defaultdict(lambda:defaultdict(set)))
    domain_train=defaultdict(lambda:defaultdict(lambda:defaultdict(set)))
    for (service,slot), aliases in inv.items():
        for surface,choices in aliases.items():
            for canonical,sources in choices.items():
                keep={s for s in sources if s=="public-schema" or s.startswith("train:")}
                if keep:
                    result[service,slot][surface][canonical].update(keep)
                if pooled:
                    train={s for s in keep if s.startswith("train:")}
                    if train:
                        domain_train[service.rsplit("_",1)[0],slot][surface][canonical].update(train)
    if pooled:
        for service,slots in services.items():
            for slot in slots:
                for surface,choices in domain_train[service.rsplit("_",1)[0],slot].items():
                    for canonical,ids in choices.items():
                        result[service,slot][surface][canonical].update(ids)
    return result


def main(cache,results,out):
    prepare(cache)
    schemas={s:schema(cache,s) for s in ("train","test")}
    selected,_=build_frame(cache,schemas)
    orig=json.loads((results/"cases.json").read_text())
    if [r["id"] for r in selected]!=[r["id"] for r in orig]:
        raise ValueError("Sample no longer matches the primary")
    inv,donors,vec,model,_=inventory_and_gate(cache,schemas)
    summary={}
    for name,pooled in (("train_and_schema",False),("domain_pooled_train_and_schema",True)):
        alternate=restricted(inv,schemas["test"],pooled)
        rows=evaluate_cases(selected,alternate,donors,vec,model)
        scored=summarize(rows)
        summary[name]={"strata":scored["strata"],"coverage":scored["coverage"],
                       "case_outcome_sha256":digest(json.dumps([(r["id"],r["outcomes"]) for r in rows],
                                                             ensure_ascii=False,sort_keys=True))}
    write(out,summary)
    for name,s in summary.items():
        print(name,s["coverage"]["inventory_has_gold"],s["strata"]["positive"]["methods"]["gated_nearest"],
              s["strata"]["positive"]["methods"]["gated_longer"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--results",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    main(a.cache,a.results,a.out)
