"""Finite owner-allocation histories, observed writes, and three meanings of retraction."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations,product,permutations
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
AXIS=range(3)
OPS=[("set",i,v) for i in AXIS for v in AXIS]+[("copy",i,j) for i,j in permutations(AXIS,2)]+[("swap",i,j) for i,j in combinations(AXIS,2)]
MEANINGS=("repair_now","retain_concrete","retain_rules")


def packed(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def targets(op):
    return (op[1],op[2]) if op[0]=="swap" else (op[1],)


def apply(state,op):
    kind,i,j=op
    new=list(state)
    if kind=="set":
        new[i]=j
    elif kind=="copy":
        new[i]=state[j]
    else:
        new[i],new[j]=state[j],state[i]
    return tuple(new)


def diff(before,after,ids):
    return {i:after[i] for i in ids if before[i]!=after[i]}


def replay_values(start,writes):
    state=list(start)
    for step in writes:
        for i,v in step.items():
            state[i]=v
    return tuple(state)


def variants(start,first,later):
    boards=[start]
    for op in (first,*later):
        boards.append(apply(boards[-1],op))
    patch=[diff(boards[i+1],boards[i+2],AXIS) for i in range(2)]
    concrete=[{j:boards[i+2][j] for j in targets(op)} for i,op in enumerate(later)]
    repair=replay_values(boards[-1],[{first[1]:start[first[1]]}])
    material=replay_values(start,concrete)
    replay=apply(apply(start,later[0]),later[1])
    endpoints=dict(zip(MEANINGS,(repair,material,replay)))
    results={"original_board":start,"single_inverse":repair,"changed_cells":replay_values(start,patch),
             "targeted_concrete":material,"instruction_replay":replay}
    return boards,patch,endpoints,results


def stress_kind(boards,first,later,goal,results):
    l,c,p=goal.values()
    reaffirm=any(op[0]=="set" and op[1]==first[1] and op[2]==boards[i+1][op[1]] for i,op in enumerate(later))
    if reaffirm and c!=results["changed_cells"] and c==p and c!=l:return "reaffirmation"
    if len(set(goal.values()))==3:return "three_meanings"
    if any(op[0] in ("copy","swap") for op in later) and c!=p:return "derived_owner"
    if l==c==p and p!=boards[-1] and all(first[1] not in targets(op) for op in later):return "common_outcome"
    return None


def study():
    totals=defaultdict(lambda:defaultdict(lambda:Counter(exact=0,wrong_cells=0)))
    signatures=defaultdict(lambda:{m:Counter() for m in MEANINGS})
    outcome_count=Counter()
    selected=defaultdict(list)
    first_targets=defaultdict(dict)
    collisions={}
    hash_stream=hashlib.sha256()
    count=0
    for start in product(AXIS,repeat=3):
        for first in OPS[:9]:
            if start[first[1]]==first[2]:
                continue
            for later in product(OPS,repeat=2):
                boards,patch,endpoints,answers=variants(start,first,later)
                identity=[start,first,*later]
                serial={"identity":identity,"history":boards,"endpoints":endpoints,"answers":answers}
                hash_stream.update(packed(serial)+b"\n")
                count+=1
                for name,candidate in answers.items():
                    for meaning,target in endpoints.items():
                        totals[meaning][name]["exact"]+=candidate==target
                        totals[meaning][name]["wrong_cells"]+=sum(x!=y for x,y in zip(candidate,target))
                distinct=len(set(endpoints.values()))
                outcome_count[distinct]+=1
                sig=(start,first,*boards[2:])
                for m,target in endpoints.items():
                    signatures[sig][m][target]+=1
                    if m not in collisions:
                        prev=first_targets[m].get(sig)
                        if prev and prev[0]!=target:
                            collisions[m]={"first":prev[1],"second":serial}
                        elif not prev:
                            first_targets[m][sig]=(target,serial)
                kind=stress_kind(boards,first,later,endpoints,answers)
                if kind:
                    selected[kind].append((sha(packed(identity)),serial))
    limits={}
    for m in MEANINGS:
        hist=[v[m] for v in signatures.values()]
        limits[m]={"observations":len(hist),"ambiguous_observations":sum(len(c)>1 for c in hist),
                   "traces_in_ambiguous_observations":sum(sum(c.values()) for c in hist if len(c)>1),
                   "oracle_ceiling_exact":sum(max(c.values()) for c in hist)}
    frozen_bank={}
    class_counts={}
    for kind in ("reaffirmation","three_meanings","derived_owner","common_outcome"):
        records=sorted(selected[kind],key=lambda r:r[0])
        class_counts[kind]=len(records)
        distinct_board=[]
        for key,serial in records:
            if all(r["identity"][0]!=serial["identity"][0] for r in distinct_board):
                distinct_board.append(dict(serial,identity_sha256=key))
            if len(distinct_board)==2:break
        frozen_bank[kind]=distinct_board
    assert count==52488 and len(OPS)==18
    return {"summary.json":{"traces":count,"method_by_meaning":totals,"diff_only_observation_bounds":limits,
                            "distinct_intended_results_histogram":outcome_count,"stress_class_counts":class_counts,
                            "stream_sha256":hash_stream.hexdigest()},
            "stress-bank.json":frozen_bank,"collision-witnesses.json":collisions}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("mode",choices=("capture","replay"))
    args=ap.parse_args()
    out=study()
    base=HERE/"evidence"
    if args.mode=="capture":
        base.mkdir(exist_ok=True)
        assert not any((base/n).exists() for n in out)
    for n,obj in out.items():
        raw=(json.dumps(obj,sort_keys=True,indent=2)+"\n").encode()
        if args.mode=="capture":
            with (base/n).open("xb") as f:f.write(raw)
        elif (base/n).read_bytes()!=raw:
            raise SystemExit("Replay differs: "+n)
    print(out["summary.json"]["traces"],out["summary.json"]["stream_sha256"])


if __name__=="__main__":main()
