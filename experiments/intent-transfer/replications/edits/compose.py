"""Pass each actual reader's proposed operation through each frozen editor."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from evaluate import document, inspect, load


def express(response):
    """The proposed operation comes from the reader and contains no answer key."""
    if response["decision"] == "clarify":
        return None
    booking, field, value = (response[k] for k in ("booking", "field", "value"))
    if not re.fullmatch(r"[\w.-]+", booking) or not re.fullmatch(r"\w+", field) or '"' in value:
        raise ValueError("Reader proposal exceeds the frozen editor's request grammar")
    return f'Set {field} on #{booking} to "{value}"'


def run(root):
    sys.path.insert(0, str(root / "edits"))
    from editors import edit
    from replay import changes
    from transport import tokens

    registered = root / "replications/registered"
    readers = registered / "edit-readers-1pm"
    cases = {x["case_id"]: x for x in load(registered / "edit-transfer-1pm.json")["cases"]}
    assignments = {(r["reader"], r["token"]): r["case_id"] for r in load(readers / "assignments.json")}
    rows, counts = [], defaultdict(Counter)
    for receipt in load(readers / "returned-receipts.json")["receipts"]:
        for line in (readers / receipt["file"]).read_text().splitlines():
            response = json.loads(line)
            words = express(response)
            cid = assignments[(receipt["reader"], response["token"])]
            case = cases[cid]
            earlier, current = document(case["printed_sheet"]), document(case["live_board"])
            for method in ("snapshot", "live", "anchored"):
                proposed_target = None
                if words is None:
                    decision, after, trace = "clarify", current, {"reason": "reader asked"}
                else:
                    decision, after, trace = edit(method, words, deepcopy(earlier), deepcopy(current))
                    if decision == "apply":
                        decision = "set"
                        _, index, field = tokens(trace["path"])
                        edited = after["rows"][int(index)]
                        proposed_target = [edited["id"], field, edited[field]]
                row = inspect(case, method, decision, after, proposed_target, trace.get("reason"), None, changes)
                row.update(reader=receipt["reader"], token=response["token"], supplied_request=words, editor_trace=trace)
                rows.append(row)
                group = counts[method]
                group["trials"] += 1
                group["reader_sets"] += words is not None
                group["applied_to_requested_target_and_value"] += row["target_correct"] is True
                group["exact_full_action_and_board"] += row["exact"]
                group["any_collateral_change"] += bool(row["collateral"])
                group["reader_clarifications_honored"] += words is None and row["exact"]
                group["editor_declined_reader_set"] += words is not None and decision == "clarify"
    return rows, dict(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows, counts = run(args.study_root.resolve())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "composed-trials.jsonl").write_text("".join(json.dumps(r, sort_keys=True)+"\n" for r in rows))
    (args.out / "composed-results.json").write_text(json.dumps(counts, indent=2, sort_keys=True)+"\n")
