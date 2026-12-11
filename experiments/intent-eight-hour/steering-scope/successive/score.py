"""Score executed successors and identify indistinguishable masked-history twins."""
import argparse
from collections import Counter
import json
from run import HERE,cases,emit,keys,pretty,sha


def load(name):
    return json.loads((HERE/name).read_bytes())


def source_mask_bound(rows,entry,truth):
    out=[]
    for base in sorted({b["base"] for b,_,_ in entry.values()}):
        worlds=sorted([(w,k) for k,(b,w,_) in entry.items() if b["base"]==base])
        views=[]
        for _,k in worlds:
            packet=rows[k]
            views.append({field:v for field,v in packet.items() if field!="case"})
        g=truth[base]
        out.append({"base":base,"identical_visible_inputs":views[0]==views[1],
                    "different_target_states":g["second"][0]!=g["second"][1]})
    return out


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("mode",choices=("capture","replay"))
    args=ap.parse_args()
    entries=cases()
    gold=keys()
    first={r["case"]:r for r in load("evidence/first-actions.json")}
    second=load("evidence/second-actions.json")
    for which in ("first","second"):
        seal=load(f"evidence/{which}-seal.json")
        for name,signature in seal["generated"].items():
            assert sha((HERE/name).read_bytes())==signature
    audience={}
    for path in sorted((HERE/"packets/second").glob("*.json")):
        if path.stem in ("mint","sand","clay","reed"):
            audience.update({r["case"]:r for r in json.loads(path.read_bytes())["cases"]})
    bounds=source_mask_bound(audience,entries,gold)
    grades=[]
    rollbacks=[]
    for row in second:
        k=row["case"]
        arm=row["arm"]
        b,w,_=entries[k]
        g=gold[b["base"]]
        prior=first[k]
        r=row["outcome"]
        true_mid=g["first"]
        wanted=g["second"][w]
        full=first[k]["outcome"]["state"]
        first_ok=prior["outcome"]["accepted"] and full==true_mid
        history=b["kind"] in ("team_undo","personal_undo")
        ambiguous=b["kind"]=="ambiguous"
        target_lane=None
        history_available=False
        if history:
            target_lanes=[lane for lane in true_mid if true_mid[lane]!=wanted[lane]]
            if len(target_lanes)!=1:
                raise ValueError("Historical restoration key must change one lane")
            target_lane=target_lanes[0]
            history_available=arm=="visible" and any(c["queue"]==target_lane and c["before"]==wanted[target_lane] for c in prior["receipt"])
        needed_focus=g["focus"] if ambiguous or history and not history_available else None
        exact_applied=r["op"]=="apply" and r["state"]==wanted
        correct_ask=r["op"]=="ask" and r.get("focus")==needed_focus
        if not r["accepted"]: mark="rejected"
        elif r["op"]=="ask":
            mark="appropriate_question" if correct_ask else ("avoidable_question" if needed_focus is None else "wrong_question")
        elif ambiguous:mark="guessed_scope"
        elif exact_applied:mark="unsupported_exact_guess" if needed_focus else "grounded_exact_edit"
        else:mark="wrong_edit"
        collateral=None if wanted is None else sum(r["state"][l]!=wanted[l] for l in full if full[l]==wanted[l])
        grades.append({"case":k,"base":b["base"],"world":w,"kind":b["kind"],"arm":arm,"first_exact":first_ok,
                       "prior_needed_lane":target_lane,"history_available":history_available,"needed_focus":needed_focus,
                       "mark":mark,"end_to_end":first_ok and mark in ("grounded_exact_edit","appropriate_question"),
                       "applied_true_state":exact_applied,"unchanged_queues_disturbed":collateral,"question":r.get("question"),
                       "plausible_ambiguous_state":ambiguous and r["op"]=="apply" and r["state"] in g["alternatives"]})
        if arm=="visible" and history:
            blanket=dict(full)
            for e in prior["receipt"]:blanket[e["queue"]]=e["before"]
            rollbacks.append({"case":k,"state":blanket,"exact":blanket==wanted,"disturbed_unchanged_queues":sum(blanket[l]!=wanted[l] for l in full if full[l]==wanted[l])})
    counts={}
    for arm in ("hidden","visible"):
        subset=[r for r in grades if r["arm"]==arm]
        counts[arm]={"end_to_end":sum(r["end_to_end"] for r in subset),"final_applied_true_state":sum(r["applied_true_state"] for r in subset),
                     "marks":Counter(r["mark"] for r in subset),"unchanged_queues_disturbed":sum(r["unchanged_queues_disturbed"] or 0 for r in subset),
                     "by_kind":{kind:Counter(r["mark"] for r in subset if r["kind"]==kind) for kind in sorted({r["kind"] for r in subset})}}
    summary={"first_exact":sum(r["outcome"]["state"]==gold[r["base"]]["first"] and r["outcome"]["accepted"] for r in first.values()),
             "first_n":len(first),"masked_twin_checks":bounds,"by_arm":counts,
             "blanket_undo_exact":sum(r["exact"] for r in rollbacks),"blanket_undo_n":len(rollbacks)}
    for name,obj in (("grades",grades),("summary",summary),("scripted-whole-undo",rollbacks)):
        emit("evidence/"+name+".json",pretty(obj),args.mode)
    print(json.dumps(summary["by_arm"],sort_keys=True))


if __name__=="__main__":
    main()
