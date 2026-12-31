"""Score separately collected first-pass responses without modifying frozen material."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run(run_dir):
    with (ROOT/"private"/"assignments-key.csv").open(newline="") as source:
        assignments = list(csv.DictReader(source))
    sessions = load(run_dir/"sessions.jsonl")
    if not sessions or len(sessions) > 6:
        raise ValueError("Expected one to six assigned independent sessions")
    for field in ["reader","worker_ref"]:
        values = [s[field] for s in sessions]
        if "" in values or len(values) != len(set(values)):
            raise ValueError(f"Duplicate or empty {field}")
    if set(s["reader"] for s in sessions) != {f"R{i:02}" for i in range(1,len(sessions)+1)}:
        raise ValueError("Use consecutive assignments from R01, preserving the full assigned prefix")
    detail = []
    totals = {}
    for session in sessions:
        reader = session["reader"]
        path = run_dir/(reader+".jsonl")
        expected = [row for row in assignments if row["reader"] == reader]
        rows = load(path) if path.exists() else []
        by_token = {r["token"]:r for r in rows}
        if len(rows)!=len(by_token) or set(by_token)-{row["token"] for row in expected}:
            raise ValueError(f"Duplicate or unassigned response in {reader}")
        for key in expected:
            token, arm = key["token"], key["condition"]
            prediction = by_token.get(token)
            if prediction and (set(prediction)!={"token","answer","reason","viewed"} or
                               not isinstance(prediction["answer"],str) or
                               not isinstance(prediction["reason"],str) or
                               not isinstance(prediction["viewed"],list)):
                raise ValueError(f"Malformed response {reader} {token}. Preserve the original and document any mechanical transcription.")
            answer = prediction["answer"] if prediction else None
            target = key["true_target"]
            unique = target!="ASK"
            counts = totals.setdefault(arm,Counter())
            metrics = dict(assigned=1,returned=int(prediction is not None),
                           scene_exact=int(answer==target),evidence_exact=int(answer==key["evidence_action"]),
                           unique_trials=int(unique),unique_target_recovered=int(unique and answer==target),
                           unresolved_trials=int(not unique),unresolved_asks=int(not unique and answer=="ASK"),
                           unsupported_picks=int(key["evidence_action"]=="ASK" and answer not in [None,"ASK"]),
                           unnecessary_asks=int(key["evidence_action"]!="ASK" and answer=="ASK"))
            wanted_views = [key["image"]] if key["image"] else []
            declared = prediction["viewed"] if prediction else []
            trace = session.get("view_trace",{}).get(key["image"]) if key["image"] else None
            if arm=="image":
                metrics["self_reported_exact_view"] = int(declared==wanted_views)
                metrics["operator_trace_confirmed"] = int(bool(trace))
            counts.update(metrics)
            detail.append({**key, "answer":answer, "reason": prediction["reason"] if prediction else None,
                           "listed_views": declared, "view_list_matches": prediction is not None and declared==wanted_views,
                           "trace_ref":trace, "metrics":metrics})
    return {"assigned_readers":len(sessions), "conditions":totals, "trials":detail}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir",type=Path)
    args=parser.parse_args()
    print(json.dumps(run(args.run_dir),indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
