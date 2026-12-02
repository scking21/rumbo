"""Audit the distinction between a new write, a new alias and an annotated matched referent."""

import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

from inputs import dialogues,write
from study import METHODS,PROPOSAL,contains,digest,names,norm,state,surface_pairs

CATEGORIES=("absent_in_current_state","accepted_current_alias","present_but_unmatched_current_alias")


def main(cache,results,out):
    rows=json.loads((results/"cases.json").read_text())
    chosen={r["dialogue_id"]:r for r in rows}
    by_case={}
    counts={s:{m:Counter() for m in METHODS} for s in ("reject","affirm_unchanged")}
    issues=Counter()
    source_map=defaultdict(lambda:defaultdict(lambda:defaultdict(set)))
    replacement_keys={(r["service"],r["slot"]) for r in rows if r["change"]=="replacement"}
    for split in ("train","test"):
        schema=json.loads((cache/split/"schema.json").read_text())
        for s in schema:
            for slot in s["slots"]:
                key=(s["service_name"],slot["name"])
                if key in replacement_keys:
                    for v in slot.get("possible_values",[]):
                        value=norm(v)
                        source_map[key][value][value].add("schema")
        for d in dialogues(cache,split):
            for turn in d["turns"]:
                if turn["speaker"]=="SYSTEM":
                    for f in turn["frames"]:
                        for a in f["actions"]:
                            key=(f["service"],a.get("slot",""))
                            if key in replacement_keys:
                                for value,canonical in surface_pairs(a):
                                    source_map[key][value][canonical].add(split+":"+d["dialogue_id"])
    for d in dialogues(cache,"test"):
        row=chosen.get(d["dialogue_id"])
        if not row:continue
        t=d["turns"][row["turn"]]
        f=next(f for f in t["frames"] if f["service"]==row["service"])
        slot=row["slot"]
        current=state(f).get(slot,set())
        current_hash={digest(v) for v in current}
        prior=d["turns"][row["turn"]-1]
        frames=[f for f in prior["frames"] if f["service"]==row["service"]]
        item={}
        if row["stratum"]!="positive":
            for m,res in row["outcomes"].items():
                if res["result"]!="wrong_update":continue
                if not current:
                    cls=CATEGORIES[0]
                elif current_hash&set(res["prediction_sha256"]):
                    cls=CATEGORIES[1]
                else:
                    cls=CATEGORIES[2]
                counts[row["stratum"]][m][cls]+=1
                item[m]=cls
        else:
            named={v for f in frames for a in f["actions"] if a["slot"]==slot for pair in surface_pairs(a) for v in pair}
            spanned={norm(prior["utterance"][s["start"]:s["exclusive_end"]]) for f in frames for s in f["slots"] if s["slot"]==slot}
            if row["outcomes"]["gated_nearest"]["result"]=="correct_update":
                item["nearest_has_same_slot_annotated_support"]=bool((named|spanned)&current)
                issues["nearest_correct_with_same_slot_grounding" if item["nearest_has_same_slot_annotated_support"] else "nearest_correct_without_same_slot_grounding"]+=1
            if row["outcomes"]["gated_structured"]["result"]=="correct_update":
                prop={v for f in frames for a in f["actions"] if a["slot"]==slot and a["act"] in PROPOSAL
                      for pair in surface_pairs(a) for v in pair}
                shown=any(contains(prior["utterance"],v) for v in prop)
                item["structured_proposal_value_literally_shown"]=shown
                issues["structured_correct_with_visible_proposal_alias" if shown else "structured_correct_without_visible_proposal_alias"]+=1
            if row["change"]=="replacement":
                prior_state=next(state(p).get(slot,set()) for previous in reversed(d["turns"][:row["turn"]])
                                 if previous["speaker"]=="USER" for p in previous["frames"] if p["service"]==row["service"])
                source="test:"+row["dialogue_id"]; mapping=source_map[row["service"],slot]
                def possibilities(aliases):
                    result=set(aliases)
                    for alias in aliases:
                        for canonical,ids in mapping.get(alias,{}).items():
                            if ids-{source}:result.add(canonical)
                    return result
                bridged=bool(possibilities(prior_state)&possibilities(current))
                item["replacement_with_possible_canonical_bridge"]=bridged
                issues["replacement_with_possible_canonical_bridge" if bridged else "replacement_without_inventory_bridge"]+=1
        by_case[row["id"]]=item
    predicates={
        "earlier_context_gain":lambda r: r["stratum"]=="positive" and r["outcomes"]["gated_longer"]["result"]=="correct_update" and r["outcomes"]["gated_nearest"]["result"]!="correct_update",
        "metadata_resolves_surface_miss":lambda r:r["stratum"]=="positive" and r["outcomes"]["gated_structured"]["result"]=="correct_update" and r["outcomes"]["gated_nearest"]["result"]!="correct_update",
        "text_right_metadata_wrong":lambda r:r["stratum"]=="positive" and r["outcomes"]["gated_nearest"]["result"]=="correct_update" and r["outcomes"]["gated_structured"]["result"]!="correct_update",
        "ungated_wrong_gated_keep_after_rejection":lambda r:r["stratum"]=="reject" and r["outcomes"]["nearest"]["result"]=="wrong_update" and r["outcomes"]["gated_nearest"]["result"]=="keep",
        "affirmative_no_change_false_assignment":lambda r:r["stratum"]=="affirm_unchanged" and r["outcomes"]["gated_nearest"]["result"]=="wrong_update",
        "full_history_wrong":lambda r:r["stratum"]=="positive" and r["outcomes"]["gated_longer"]["result"]=="wrong_update",
    }
    witnesses={}
    for name,p in predicates.items():
        pool=[r for r in rows if p(r)]
        if pool:
            r=min(pool,key=lambda r:digest("SGD-witness-20261202|"+name+"|"+r["id"]))
            witnesses[name]={"id":r["id"],"eligible":len(pool),"diagnostic":by_case[r["id"]]}
    write(out,{"control_wrong_updates":{s:{m:{k:c[k] for k in CATEGORIES} for m,c in ms.items()} for s,ms in counts.items()},
               "positive_grounding":dict(issues),"witnesses":witnesses})
    print(dict(issues))
    for s in counts: print(s,dict(counts[s]["gated_nearest"]),dict(counts[s]["gated_structured"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True);p.add_argument("--results",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();main(a.cache,a.results,a.out)
