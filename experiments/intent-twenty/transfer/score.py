"""Re-score original and independently rewritten inputs using the frozen lane implementations."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
FIELDS=("baseline","candidate")


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


def score(root):
    sys.path.insert(0,str(root))
    from campaign import encode,load_lane
    design=json.loads((HERE/"design.json").read_text())
    reviewed={}
    for path in sorted(HERE.glob("review-*.jsonl")):
        for row in lines(path):
            assert row["status"] in ("equivalent","uncertain","changed")
            assert row["token"] not in reviewed
            reviewed[row["token"]]=row
    predictions=[]
    for lane, sha in design["implementations"].items():
        assert hashlib.sha256((root/"lanes"/lane/"experiment.py").read_bytes()).hexdigest()==sha
        impl=load_lane(lane)
        packet=json.loads((HERE/"packets"/(lane+".json")).read_text())
        rewrites=lines(HERE/"returns"/(lane+".jsonl"))
        assert len(packet)==len(rewrites)==8
        by_token={r["token"]:r["rewritten"] for r in rewrites}
        assert {p["token"] for p in packet}==set(by_token)
        for item in packet:
            token=item["token"]
            experiment=design["rows"][token]
            assert experiment["lane"]==lane
            original=impl.trial(experiment["seed"])
            assert encode(original["case"])==encode(item["material"])
            modified=deepcopy(original["case"])
            original_field=modified[item["rewrite_field"]]
            rewritten=by_token[token]
            assert type(rewritten) is type(original_field) and rewritten!=original_field
            if isinstance(rewritten,list):assert len(rewritten)==len(original_field)
            modified[item["rewrite_field"]]=rewritten
            actual={}
            for method in FIELDS:
                try:
                    actual[method]=getattr(impl,method)(deepcopy(modified))
                except Exception as exc:
                    actual[method]={"uncaught_reader_error":type(exc).__name__,"message":str(exc)}
            gold=original["gold"]
            prediction={"token":token,"lane":lane,"seed":experiment["seed"],"semantic_review":reviewed[token]["status"],
                        "gold":gold,"original":{k:original[k] for k in FIELDS},"rewritten":actual}
            predictions.append(prediction)
    assert len(predictions)==len({r["token"] for r in predictions})==len(reviewed)==48
    groups=defaultdict(Counter)
    for p in predictions:
        for lane in [p["lane"],"all"]:
            c=groups[(p["semantic_review"],lane)];c["count"]+=1
            for method in FIELDS:
                original=encode(p["original"][method])==encode(p["gold"])
                new=encode(p["rewritten"][method])==encode(p["gold"])
                c[method+"_original"]+=original;c[method+"_rewritten"]+=new
                c[method+"_uncaught"]+=isinstance(p["rewritten"][method],dict) and "uncaught_reader_error" in p["rewritten"][method]
                c[method+"_lost"]+=original and not new;c[method+"_gained"]+=new and not original
    return predictions,{status:{lane:dict(score) for (s,lane),score in groups.items() if s==status}
                        for status in sorted({k[0] for k in groups})}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=HERE.parent)
    p.add_argument("--write",action="store_true")
    a=p.parse_args()
    rows,summary=score(a.source.resolve())
    docs={"predictions.jsonl":"".join(json.dumps(r,sort_keys=True,ensure_ascii=False)+"\n" for r in rows),
          "summary.json":json.dumps(summary,indent=2,sort_keys=True)+"\n"}
    for name,data in docs.items():
        if a.write:(HERE/name).write_text(data)
        elif (HERE/name).read_text()!=data:raise SystemExit("Output mismatch: "+name)
    print(json.dumps({k:s["all"] for k,s in summary.items()},sort_keys=True))
