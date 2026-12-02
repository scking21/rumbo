"""Report source/key review effects separately from the frozen primary endpoint."""
import argparse
import json
from prepare import HERE, dump, emit, gather
from state import validated


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("capture","replay"))
    mode=parser.parse_args().mode
    review=json.loads((HERE/"evidence/source-review.json").read_bytes())["reviews"]
    lookup={(r["base"],r["variant"]):r for r in review}
    assert len(lookup)==len(review)==16
    refs=json.loads((HERE/"design/assignment.json").read_bytes())
    graded=json.loads((HERE/"evidence/graded.json").read_bytes())
    original={(r["case"],r["arm"]):r for r in graded}
    bank,_=gather()
    by_base={p["base"]:p for p in bank}
    result={arm:{"original":0,"alternate_inclusive":0,"undisputed_exact":0,"undisputed_n":0} for arm in ("full","patch")}
    disputes=[]
    for action in (json.loads(s) for s in (HERE/"evidence/actions.jsonl").read_text().splitlines()):
        arm=action["desk"].split("-")[0]
        case=action["case"]
        ref=refs[case]
        r=lookup[ref["base"],ref["variant"]]
        assert r["verdict"] in ("supported","ambiguous","key_error")
        exact=original[case,arm]["exact"]
        counts=result[arm]
        counts["original"]+=exact
        if r["verdict"]=="supported":
            counts["undisputed_n"]+=1
            counts["undisputed_exact"]+=exact
        alt=r.get("alternative")
        matches=False
        if alt is not None:
            p=by_base[ref["base"]]
            matches=action["trial"]["accepted"] and action["trial"]["state"]==validated(alt,p["catalog"],p["owners"])
        counts["alternate_inclusive"]+=exact or matches
        if r["verdict"]!="supported":
            disputes.append({"case":case,"arm":arm,"base":ref["base"],"variant":ref["variant"],
                             "verdict":r["verdict"],"matched_original":exact,"matched_alternative":matches})
    data={"results":result,"disputed_cases":len({r["case"] for r in disputes}), "disputes":disputes}
    emit(HERE/"evidence/sensitivity.json",dump(data),mode)
    print(json.dumps(result,sort_keys=True))


if __name__=="__main__":
    main()
