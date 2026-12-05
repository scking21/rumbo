"""Check an immutable prefix and re-run original model inputs from each observed stratum."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sqlite3

from frame import Frame, canonical, metrics, sha
from worker import ROOT, infer, model, passage, utc


def inspect(args):
    db = sqlite3.connect(f"file:{args.state / 'state.sqlite'}?mode=ro", uri=True)
    db.execute("begin")
    count = db.execute("select count(*) from jobs").fetchone()[0]
    stop = count if args.stop is None else args.stop
    if stop < 1 or stop > count:
        raise ValueError("Requested interval is outside the committed prefix")
    strata, selected = Counter(), {}
    prev = "0" * 64
    gaps, windows, sums = [], {}, Counter()
    old_end = None
    for i, uid, body, receipt in db.execute("select i,id,body,chain from jobs where i < ? order by i", (stop,)):
        row = json.loads(body)
        if i != sums["units"] or uid != row["unit_id"] or hashlib.sha256(bytes.fromhex(prev) + body.encode()).hexdigest() != receipt:
            raise ValueError("Ledger chain or index differs")
        prev = receipt
        sums["units"] += 1
        sums["working_wall_ns"] += row["work_ns"]
        strata[row["stratum"]] += 1
        start = datetime.fromisoformat(row["start_utc"])
        end = datetime.fromisoformat(row["end_utc"])
        if old_end is not None:
            gaps.append((start-old_end).total_seconds())
        old_end = end
        if row["run"] not in windows:
            windows[row["run"]] = [row["start_utc"], row["end_utc"]]
        windows[row["run"]][1] = row["end_utc"]
        for cond in row["conditions"].values():
            sums["real_calls"] += cond["num_calls"]
            sums["inference_wall_ns"] += cond["wall_ns"]
            sums["inference_cpu_ns"] += cond["cpu_ns"]
        rank = sha("registered-replay-sample-v1|" + uid)
        key = (row["phase"], row["stratum"])
        if key not in selected or rank < selected[key][0]:
            selected[key] = (rank, i, row)
    db.rollback()
    db.close()
    engine, tokenizer = model(args.model)
    checked = []
    offset = 0
    for phase in ("test", "train"):
        rows = [(i,r) for (p,_),(_,i,r) in selected.items() if p == phase]
        if not rows:
            continue
        frame = Frame(args.source, phase)
        for i, row in sorted(rows):
            unit = frame.units[i-offset]
            if unit[0] != row["unit_id"]:
                raise ValueError("Case order differs")
            q, views = frame.build(unit)
            for name, turns in views.items():
                ctx, drops = passage(q, turns, tokenizer)
                ref = row["conditions"][name]
                if sha(canonical([q,ctx])) != ref["input"] or drops != ref["dropped_turns"]:
                    raise ValueError("Input digest differs")
                prediction, _ = infer(engine, tokenizer, q, ctx)
                a,b = prediction["span_chars"]
                answer = ctx[a:b] if prediction["margin"] > 0 else ""
                ex,f1 = metrics(answer,unit[-1])
                if (ref["span"] != [a,b] or abs(ref["margin"] - prediction["margin"]) > 1e-5
                        or (ref["exact"],ref["f1"],ref["answered"]) != (ex,f1,bool(answer))):
                    raise ValueError(f"Replay differed for {i}:{name}")
            checked.append({"index":i,"id":unit[0],"stratum":row["stratum"],"views":len(views)})
        offset += len(frame.units)
    earliest = min(a for a,_ in windows.values())
    latest = max(b for _,b in windows.values())
    elapsed = (datetime.fromisoformat(latest)-datetime.fromisoformat(earliest)).total_seconds()
    return {"snapshot_verified_utc":utc(),"first":earliest,"last":latest,"prefix_units":stop,"chain":prev,
            "measured":dict(sums),"observed_span_seconds":elapsed,"max_gap_between_rows_seconds":max(gaps,default=0),
            "gaps_over_one_second":sum(g>1 for g in gaps),"sessions":windows,
            "stratum_counts":dict(strata),"new_model_calls_for_replay":sum(s["views"] for s in checked),"sampled":checked}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state",type=Path,default=ROOT/"continuous-state")
    p.add_argument("--source",type=Path,default=ROOT/"dialogue-confirmations/cache")
    p.add_argument("--model",type=Path,default=ROOT/"answerability/input")
    p.add_argument("--stop",type=int)
    p.add_argument("--out",type=Path)
    args = p.parse_args()
    result = inspect(args)
    content = json.dumps(result,indent=2,sort_keys=True)+"\n"
    if args.out:
        with args.out.open("x") as output:
            output.write(content)
    else:
        print(content,end="")
