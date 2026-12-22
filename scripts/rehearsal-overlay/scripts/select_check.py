#!/usr/bin/env python3
"""Choose one observational matrix to review. This offline calculation has no executor or authority."""
import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sys

class Invalid(ValueError):
    pass

def need(ok, reason):
    if not ok:
        raise Invalid(reason)

def fields(value,names):
    need(isinstance(value,dict) and set(value)==set(names.split()),"unexpected or missing fields")

def token(s):
    need(isinstance(s,str) and s and len(s)<=160 and s==s.strip() and s.isprintable(),"invalid identifier")
    return s

def seq(a,limit):
    need(isinstance(a,list) and len(a)<=limit,"invalid or oversized list")
    return a

def distinct(a,limit):
    a=[token(x) for x in seq(a,limit)];need(len(set(a))==len(a),"duplicate identifiers")
    return set(a)

def dedup(items):
    d={}
    for k,v in items:
        need(k not in d,"duplicate JSON key")
        d[k]=v
    return d

def read(p,expected_pin=None):
    need(p.is_file(),"select a regular file")
    with p.open("rb") as f:
        data=f.read(131073)
    need(len(data)<=131072,"input exceeds limit")
    if expected_pin is not None:
        need(isinstance(expected_pin,str) and len(expected_pin)==64 and all(ch in "0123456789abcdef" for ch in expected_pin),
             "supply a lowercase reviewed SHA-256 from an independent approved source")
        need(hashlib.sha256(data).hexdigest()==expected_pin,"observation-file pin mismatch")
    return json.loads(data.decode("utf-8"),object_pairs_hook=dedup)

def signature(row):
    return tuple(token(row[k]) for k in ("id","method","surface","input"))

def score(row,hypotheses):
    predictions=row["predictions"]
    if not isinstance(predictions,dict) or set(predictions)!=hypotheses:
        return None
    labels={}
    for h,vals in predictions.items():
        try:
            options=distinct(vals,32)
        except Invalid:
            return None
        # These are missing predictions, not observable discriminators.
        if not options or any(x.casefold() in {"?","unknown","unmapped","tbd","unspecified"} for x in options):
            return None
        labels[h]=options
    counts={}
    for outcomes in labels.values():
        for outcome in outcomes:
            counts[outcome]=counts.get(outcome,0)+1
    worst=max(counts.values())
    separated=sum(not (labels[a]&labels[b]) for a,b in combinations(labels,2))
    return ({"worst_remaining":worst,"guaranteed_eliminations":len(hypotheses)-worst,
            "fully_separated_pairs":separated,"cost_units":row["cost_units"]},counts)

def matrix_id(p,row,hypotheses,*,legacy=False):
    # A prediction is a set of exact result codes. Normalize order only: keep spelling, multiplicity
    # and every other field. Malformed rows remain ineligible. Legacy fingerprints bind their original array order.
    if not legacy and isinstance(row.get("predictions"),dict):
        row={**row,"predictions":{h:sorted(v) if isinstance(v,list) and all(isinstance(x,str) for x in v) else v
                                   for h,v in row["predictions"].items()}}
    doc={"project":p["project"],"basis":p["basis"],"hypotheses":sorted(hypotheses),"check":row}
    raw=json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()

def matrix_ids(p):
    fields(p,"project basis hypotheses checks")
    token(p["project"]);token(p["basis"]);hypotheses=distinct(p["hypotheses"],32);need(len(hypotheses)>=2,"need distinct hypotheses")
    result={}
    for row in seq(p["checks"],128):
        fields(row,"id method surface input cost_units predictions")
        i=signature(row)[0];need(i not in result,"duplicate check ID")
        result[i]=matrix_id(p,row,hypotheses)
    return {"status":"unreviewed-fingerprints","normalization":"result-set-order-only","map_ids":result,"review_verified":False,"authorized_starts":[]}

def observation_problem(material,p,row,reference,hypotheses):
    # The CLI checks the independently supplied byte pin. Matching these records checks their content,
    # not the origin or truth of an opaque label or a guarantee about all future outcomes.
    if material is None:
        return "pinned-observation-content-required"
    if not isinstance(material,dict) or set(material)!={"version","project","basis","records"}:
        return "unrecognized-observation-content"
    if type(material["version"]) is not int or material["version"]!=1 or any(material[k]!=p[k] for k in ("project","basis")):
        return "observation-project-or-basis-mismatch"
    if not isinstance(material["records"],list) or len(material["records"])>256:
        return "invalid-observation-record-list"
    matches=[v for v in material["records"] if isinstance(v,dict) and v.get("reference")==reference and v.get("check")==row["id"]]
    if len(matches)!=1:
        return "missing-or-ambiguous-observation-record"
    record=matches[0]
    if (set(record)!={"reference","check","method","surface","input","kind","observations"} or record["kind"]!="observed"
        or any(record[k]!=row[k] for k in ("method","surface","input"))):
        return "observation-content-scope-mismatch"
    readings=record["observations"]
    if not isinstance(readings,list) or not 1<=len(readings)<=1024:
        return "invalid-observation-rows"
    seen=set();by_h={h:set() for h in hypotheses}
    for reading in readings:
        if not isinstance(reading,dict) or set(reading)!={"run","hypothesis","result"}:
            return "invalid-observation-row"
        try:
            run,h,y=(token(reading[k]) for k in ("run","hypothesis","result"))
        except Invalid:
            return "invalid-observation-label"
        if run in seen or h not in by_h:
            return "duplicate-run-or-unknown-hypothesis"
        by_h[h].add(y);seen.add(run)
    if any(by_h[h]!=set(row["predictions"][h]) for h in hypotheses):
        return "observations-do-not-cover-declared-classes"
    return None

def partition(row):
    support={}
    for h,values in row["predictions"].items():
        for v in values:support.setdefault(v,set()).add(h)
    groups=sorted({tuple(sorted(x)) for x in support.values()})
    return row["surface"],tuple(groups)

def select(p,g,material=None):
    fields(p,"project basis hypotheses checks")
    need(isinstance(g,dict),"expected guard")
    fields({k:v for k,v in g.items() if k!="prediction_reviews"},"project basis stopped excluded_surfaces eligibility history")
    for k in ("project","basis"):
        need(token(p[k])==token(g[k]),"project or basis mismatch")
    need(type(g["stopped"]) is bool,"stopped must be a boolean")
    hypotheses=distinct(p["hypotheses"],32);need(len(hypotheses)>=2,"supply at least two distinct hypotheses")
    excluded=distinct(g["excluded_surfaces"],128)
    grants={}
    for q in seq(g["eligibility"],256):
        fields(q,"id method surface input state reference")
        s=signature(q);need(q["state"] in ("permitted","unknown","denied"),"unknown eligibility state")
        token(q["reference"]);grants.setdefault(s,[]).append(q["state"])
    reviews={}
    for q in seq(g.get("prediction_reviews",[]),256):
        fields(q,"id map_id state reference")
        i=token(q["id"]);h=token(q["map_id"]);need(q["state"] in ("reviewed","speculative","stale","unknown"),"invalid map review state")
        source=q["reference"]
        valid_source=isinstance(source,str) and len(source)<=160 and source.isprintable() and bool(source.strip()) and source==source.strip()
        reviews.setdefault((i,h),[]).append(source if q["state"]=="reviewed" and valid_source else None)
    history=set()
    for q in seq(g["history"],512):
        fields(q,"basis method surface input state")
        k=tuple(token(q[v]) for v in ("basis","method","surface","input"))
        need(q["state"] in ("observed","inconclusive","not-started"),"unknown history state")
        if q["state"]!="not-started":
            history.add(k)
    held={};scores={};ids=set();conditional={};grounded={};partitions={}
    for row in seq(p["checks"],128):
        fields(row,"id method surface input cost_units predictions")
        i,method,surface,basis=signature(row);need(i not in ids,"duplicate check ID");ids.add(i)
        need(type(row["cost_units"]) is int and 0<row["cost_units"]<=1000000,"invalid cost units")
        states=grants.get((i,method,surface,basis),[])
        if g["stopped"]:reason="run-stopped"
        elif surface in excluded:reason="excluded-surface"
        elif not states:reason="no-exact-scope-evidence"
        elif len(states)!=1:reason="ambiguous-scope-evidence"
        elif states!=["permitted"]:reason="no-recorded-permission"
        elif (g["basis"],method,surface,basis) in history:reason="same-observation-already-attempted"
        else:
            evaluation=score(row,hypotheses)
            if evaluation is None:
                reason="incomplete-predictions"
            else:
                observed,counts=evaluation
                matching_ids={matrix_id(p,row,hypotheses),matrix_id(p,row,hypotheses,legacy=True)}
                decisions=[x for h in matching_ids for x in reviews.get((i,h),())]
                if len(decisions)!=1 or decisions[0] is None:
                    held[i]="missing-current-reviewed-predictions"
                    continue
                problem=observation_problem(material,p,row,decisions[0],hypotheses)
                if problem:
                    held[i]=problem
                    continue
                grounded[i]="exact-observed-class-coverage"
                partitions[i]=partition(row)
                if observed["guaranteed_eliminations"]==0:
                    possible={v:len(hypotheses)-n for v,n in counts.items() if n<len(hypotheses)}
                    if possible:
                        conditional[i]={"unobserved_possible_eliminations":possible,
                                        "no_reduction_results":sorted(v for v,n in counts.items() if n==len(hypotheses)),
                                        "observed":False}
                        reason="conditional-only-no-guaranteed-separation"
                    else:
                        reason="no-declared-result-separates"
                else:
                    scores[i]=observed
                    continue
        held[i]=reason
    order=sorted(scores,key=lambda i:(-scores[i]["guaranteed_eliminations"],-scores[i]["fully_separated_pairs"],scores[i]["cost_units"],i))
    chosen=order[0] if order else None
    options={}
    display_tie={}
    if chosen:
        tied=[i for i in order if scores[i]==scores[chosen]]
        if len({partitions[i] for i in tied})>1:
            options={i:{"surface":partitions[i][0],"possible_remaining_groups":partitions[i][1]} for i in tied}
            chosen=None
        elif len(tied)>1:
            # Ranking and partition are identical; the first ID is display order, not evidence.
            display_tie={"display_tie_break":{
                "basis":"same-score-surface-and-possible-remaining-groups",
                "rule":"administrative-stable-id-only",
                "equivalent_check_ids":tied}}
    return int(chosen is None),{"status":"conditional-content-backed-option" if chosen else "hold","review_candidate":chosen,
                                "trusted_recommendation":None,"tradeoff_options":options,"material_evidence":grounded,
                                "scores":scores,"held":held,"conditional_only":conditional,"authorized_starts":[],"diagnosis_verified":False,
                                "prediction_and_scope_origin":"not-verified",**display_tie}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("plan",type=Path);p.add_argument("guard",nargs="?",type=Path);p.add_argument("--map-ids",action="store_true",help="fingerprint exact proposed matrices without reviewing or authorizing them");p.add_argument("--review-file",type=Path,help="separately obtained structured observations, not predictions or a footer reference")
    p.add_argument("--review-sha256",help="expected observation-file digest from independently reviewed source")
    args=p.parse_args()
    try:
        if args.map_ids:
            need(args.guard is None and args.review_file is None and args.review_sha256 is None,"fingerprinting does not take guard or evidence parameters")
            code,report=0,matrix_ids(read(args.plan))
        else:
            need(args.guard is not None,"guard file required")
            need((args.review_file is None)==(args.review_sha256 is None),"supply both review file and independently sourced pin")
            material=read(args.review_file,args.review_sha256) if args.review_file is not None else None
            code,report=select(read(args.plan),read(args.guard),material)
    except Invalid as e:code,report=2,{"status":"invalid","reason":str(e),"authorized_starts":[]}
    except (ValueError,OSError,RecursionError):code,report=2,{"status":"invalid","reason":"unreadable input or invalid JSON","authorized_starts":[]}
    print(json.dumps(report,sort_keys=True));return code
if __name__=="__main__":
    sys.exit(main())
