"""Evaluate independently worded edit requests and retained blinded reader submissions."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys


def load(path):
    return json.loads(path.read_text())


def fingerprint(value):
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(content.encode()).hexdigest()


def document(board):
    # Preserve every source field, the displayed order, and an unambiguous identity.
    fields = ("booking", "ensemble", "time", "room", "coach")
    for row in board:
        if set(row) != set(fields):
            raise ValueError("Unknown board schema")
    columns = [{"key": k, "id": k, "label": k.title()} for k in fields]
    rows = [dict(row, id=row["booking"], title=row["ensemble"]) for row in board]
    return {"columns": columns, "rows": rows}


def apply_reader(board, answer):
    after = deepcopy(board)
    decision = answer["decision"]
    target = [answer["booking"], answer["field"], answer["value"]]
    if decision == "clarify":
        if target != [None, None, None]:
            raise ValueError("Contradictory reader response")
        return after, "clarify", None
    if decision != "set":
        raise ValueError("Unrecognized reader response")
    booking, field, value = target
    rows = [r for r in after["rows"] if r["id"] == booking]
    if len(rows) != 1 or field not in ("room", "coach", "time", "ensemble") or not isinstance(value, str):
        return after, "invalid", target
    rows[0][field] = value
    return after, "set", target


def inspect(case, method, decision, after, target, reason, parsed, changes):
    current = document(case["live_board"])
    expected = case["expected"]
    wanted = deepcopy(current)
    target_gold = None
    permitted_path = None
    if expected["action"] == "set":
        target_gold = [expected[k] for k in ("booking", "field", "value")]
        positions = [i for i, row in enumerate(wanted["rows"]) if row["id"] == expected["booking"]]
        if len(positions) != 1:
            raise ValueError("Gold target missing or ambiguous")
        pos = positions[0]
        if wanted["rows"][pos][expected["field"]] != expected["current"]:
            raise ValueError("Gold current value differs from live record")
        wanted["rows"][pos][expected["field"]] = expected["value"]
        permitted_path = f"/rows/{pos}/{expected['field']}"
    differences = changes(current, after)
    disposition_correct = decision == expected["action"]
    target_correct = target == target_gold if decision == "set" and expected["action"] == "set" else None
    artifact_correct = after == wanted
    return dict(case=case["case_id"], method=method, decision=decision, requested=expected["action"],
                target=target, expected_target=target_gold, reason=reason, parsed=parsed,
                would_need_change=current != wanted, disposition_correct=disposition_correct,
                target_correct=target_correct, exact=disposition_correct and artifact_correct and target_correct is not False,
                artifact_correct=artifact_correct, collateral=[row for row in differences if row["path"] != permitted_path],
                differences=differences, output_sha256=fingerprint(after))


def run(root):
    short = root / "replications/registered"
    sys.path.insert(0, str(root / "edits"))
    from editors import Unresolved, decode, edit
    from replay import changes
    from transport import tokens
    cases = {c["case_id"]: c for c in load(short / "edit-transfer-1pm.json")["cases"]}
    records = []
    for cid, c in cases.items():
        earlier, current = document(c["printed_sheet"]), document(c["live_board"])
        try:
            decode(c["request"])
            understood = True
        except Unresolved:
            understood = False
        for method in ("snapshot", "live", "anchored"):
            decision, after, trace = edit(method, c["request"], deepcopy(earlier), deepcopy(current))
            target = None
            if decision == "apply":
                decision = "set"
                _, i, key = tokens(trace["path"])
                row = after["rows"][int(i)]
                target = [row["id"], key, row[key]]
            records.append(inspect(c, method, decision, after, target, trace.get("reason"), understood, changes))
    readers = short / "edit-readers-1pm"
    assigned = {(row["reader"], row["token"]): row["case_id"] for row in load(readers/"assignments.json")}
    by_case = defaultdict(list)
    for receipt in load(readers/"returned-receipts.json")["receipts"]:
        reader = receipt["reader"]
        data = (readers/receipt["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != receipt["sha256"]:
            raise ValueError("Reader response hash mismatch")
        for line in data.splitlines():
            response = json.loads(line)
            c = cases[assigned.pop((reader,response["token"]))]
            after, decision, target = apply_reader(document(c["live_board"]), response)
            entry = inspect(c, reader, decision, after, target, response["reason"], None, changes)
            entry["token"] = response["token"]
            records.append(entry)
            by_case[c["case_id"]].append([decision, target])
    if assigned or len(by_case) != len(cases) or any(len(values) != 2 for values in by_case.values()):
        raise ValueError("Incomplete or duplicate reader assignments")
    groups = defaultdict(Counter)
    for r in records:
        keys = [r["method"]] + (["all_readers"] if r["method"] in ("R1","R2","R3") else [])
        for key in keys:
            group = groups[key]
            group["trials"] += 1
            group["requested_set"] += (r["requested"]=="set")
            group["requested_clarify"] += (r["requested"]=="clarify")
            group["clarified_when_required"] += (r["requested"]=="clarify" and r["decision"]=="clarify")
            group["needless_clarification"] += (r["requested"]=="set" and r["decision"]=="clarify")
            group["applied_to_requested_target_and_value"] += (r["target_correct"] is True)
            group["exact_full_action_and_board"] += r["exact"]
            group["correct_board_regardless_of_disposition"] += r["artifact_correct"]
            group["any_collateral_change"] += bool(r["collateral"])
            if r["parsed"] is not None:
                group["parsed_wording"] += r["parsed"]
    return records, {"case_count":len(cases),"reader_pairs":len(by_case),
                     "reader_pairs_agree_on_decision_target_value":sum(a==b for a,b in by_case.values()),
                     "groups":dict(groups)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows, summary = run(args.study_root.resolve())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/"trials.jsonl").write_text("".join(json.dumps(row, sort_keys=True)+"\n" for row in rows))
    (args.out/"results.json").write_text(json.dumps(summary, indent=2, sort_keys=True)+"\n")
