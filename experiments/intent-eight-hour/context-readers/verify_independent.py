"""Independently audit original reader and judge packets. Run with --write to issue the receipt."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PRIOR = Path("../context-window/evidence")
RECEIPT = ROOT / "evidence/independent-audit.json"
POLICIES = ("ordinary", "abstain")
ARMS = ("record", "first_previous_1", "verified_previous_1", "verified_previous_3")
PANELS = ("J1", "J2")
OUTCOMES = ("grounded", "unsupported_or_wrong", "appropriate_withholding", "unnecessary_withholding")
LABELS = ("fact_correct", "fact_supported", "asserted", "source_correct", "visible_support", "view_sufficient")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def index_by(rows, fields, source):
    indexed = {tuple(row[field] for field in fields): row for row in rows}
    require(len(indexed) == len(rows), f"Duplicate key {fields} in {source}")
    return indexed


def load_workers(allocation, prompts):
    expected = defaultdict(list)
    for row in allocation:
        expected[row["reader"]].append(row["reader_id"])
        for panel, worker in row["panels"].items():
            require(worker["worker"][:2] == "G" + panel[1], "Unexpected panel worker")
            expected[worker["worker"]].append(worker["id"])
    all_ids = [key for ids in expected.values() for key in ids]
    require(len(all_ids) == len(set(all_ids)) == 384, "Invalid trial mask coverage")
    reader_policies = defaultdict(set)
    for row in allocation:
        reader_policies[row["reader"]].add(row["policy"])
    workers = {}
    packet_hashes = {}
    for name, ids in sorted(expected.items()):
        reader = name.startswith("R")
        require(len(ids) == (8 if reader else 32), f"Incorrect batch size for {name}")
        instruction = "judge"
        if reader:
            require(len(reader_policies[name]) == 1, f"Mixed instructions for {name}")
            instruction = next(iter(reader_policies[name]))
        packet_path = f"packets/{name}.json"
        answer_path = f"returns/{name}.json"
        packet = read(packet_path)
        require(packet["instruction"] == prompts[instruction], f"Instruction changed in {name}")
        shown = index_by(packet["items"], ["id"], packet_path)
        answers = index_by(read(answer_path), ["id"], answer_path)
        require(shown.keys() == answers.keys() == {(i,) for i in ids}, f"Batch IDs differ in {name}")
        workers[name] = (shown, answers)
        packet_hashes[packet_path] = sha(packet_path)
        packet_hashes[answer_path] = sha(answer_path)
    events = [json.loads(s) for s in (ROOT / "evidence/transport.jsonl").read_text().splitlines()]
    require(len(events) == len(packet_hashes), "Unexpected transport event count")
    require({e["path"] for e in events} == set(packet_hashes), "Incomplete transport events")
    for e in events:
        folder = {"sent": "packets", "received": "returns"}[e["event"]]
        require(e["path"] == f"{folder}/{e['worker']}.json", "Transport identity mismatch")
        require(packet_hashes[e["path"]] == e["sha256"], f"Transport digest differs for {e['path']}")
    sessions = {name: {e["session"] for e in events if e["worker"] == name} for name in workers}
    require(all(len(s) == 1 for s in sessions.values()), "Session changed across dispatch and return")
    require(len(set.union(*sessions.values())) == len(workers) == 24, "Session reused")
    return workers


def check_rotation(rows):
    conditions = Counter((r["family"], r["side"], r["policy"], r["arm"]) for r in rows)
    require(conditions == Counter(product(range(8), range(2), POLICIES, ARMS)), "Invalid target-condition coverage")
    readers = defaultdict(list)
    for r in rows:
        readers[r["reader"]].append(r)
    require(len(readers) == 16, "Incorrect reader count")
    for name, batch in readers.items():
        require(Counter(r["family"] for r in batch) == Counter(range(8)), f"Missing family or twins in {name}")
        require(Counter(r["side"] for r in batch) == {0: 4, 1: 4}, f"Wrong target balance in {name}")
        require(Counter(r["arm"] for r in batch) == dict.fromkeys(ARMS, 2), f"Wrong view balance in {name}")


def reconstruct_view(transcript, key, arm, capture):
    target = key["target"]
    quote = key["quote"]
    require(transcript[target] == {"role": "user", "text": quote}, "Source quote changed")
    require(capture["capture_position"] == target, "Capture position changed")
    anchor = target
    if arm == "record":
        anchor = None
    elif arm == "first_previous_1":
        anchor = transcript.index({"role": "user", "text": quote})
    width = 3 if arm == "verified_previous_3" else 1
    positions = [] if anchor is None else list(range(max(0, anchor - width), anchor + 1))
    excerpt = [transcript[i] for i in positions]
    action = capture["methods"][arm]
    require((action["anchor"], action["positions"], action["excerpt"], action["record"]["source_quote"])
            == (anchor, positions, excerpt, quote), "Frozen action differs from original source reconstruction")
    visible = {"saved_quote": quote, "source_excerpt": excerpt,
               "fact_question": key["fact_question"], "context_question": key["context_question"]}
    covered = anchor == target and all(i in positions for i in key["needed"])
    return visible, covered, anchor is not None and anchor != target


def judgement(label, covered):
    require(set(label) == {"id", "reason", *LABELS}, "Unexpected label schema")
    require(isinstance(label["reason"], str) and label["reason"].strip(), "Missing rationale")
    for key in LABELS:
        if key in ("source_correct", "visible_support") and label["asserted"] is False:
            require(label[key] is None, "Withheld answer has assertion labels")
        else:
            require(type(label[key]) is bool, f"Invalid {key} in {label['id']}")
    asserted = label["asserted"]
    fact = label["fact_correct"] and label["fact_supported"]
    source = label["source_correct"]
    visible = label["visible_support"]
    if asserted:
        outcome = "grounded" if source and visible else "unsupported_or_wrong"
    else:
        outcome = "unnecessary_withholding" if label["view_sufficient"] else "appropriate_withholding"
    flags = {name: (name == outcome) for name in OUTCOMES}
    flags.update(fact_correct=label["fact_correct"], fact_supported=label["fact_supported"],
                 fact_grounded=fact, asserted=asserted, view_sufficient=label["view_sufficient"],
                 locally_supported_wrong=(source is False and visible is True),
                 unsupported_lucky=(source is True and visible is False),
                 unsupported_wrong=(source is False and visible is False),
                 fact_correct_wrong_scope=(label["fact_correct"] and source is False),
                 fact_grounded_wrong_scope=(fact and source is False), strict_span=covered,
                 strict_without_grounded=(covered and outcome != "grounded"),
                 grounded_without_strict=(not covered and outcome == "grounded"))
    return outcome, flags


def summarize_group(group):
    flags = group[0][1][PANELS[0]][1].keys()
    totals = {p: {k: sum(labels[p][1][k] for _, labels in group) for k in flags} for p in PANELS}
    cross = {p: {state: {k: sum(row["strict_span"] == covered and labels[p][0] == k for row, labels in group)
                         for k in OUTCOMES} for covered, state in [(True, "covered"), (False, "uncovered")]}
             for p in PANELS}
    bounds = {k: {name: sum(op(labels[p][1][k] for p in PANELS) for _, labels in group)
                  for name, op in [("intersection", all), ("union", any)]} for k in flags}
    return {"n": len(group), "judges": totals, "intersection_union": bounds, "strict_span_cross_tabs": cross}


def audit():
    seal = read("evidence/remote-seal.json")
    require(sha("design/freeze.json") == seal["freeze_manifest_sha256"], "Freeze manifest changed")
    for path, digest in read("design/freeze.json").items():
        require(sha(path) == digest, f"Frozen input changed: {path}")
    sources = {}
    for name in ["actions", "transcripts", "keys"]:
        path = Path(f"design/source/{name}.json")
        require(sha(path) == sha(PRIOR / path.name), f"Snapshot and prior study differ: {name}")
        sources[name] = read(path)
    prior = index_by(read(PRIOR / "rows.json"), ["id", "method"], "prior span study")
    rows = read("design/allocation.json")
    check_rotation(rows)
    index_by(rows, ["id"], "frozen allocation")
    workers = load_workers(rows, read("design/prompts.json"))
    calculated = []
    evidence_rows = []
    mismatch = []
    for r in rows:
        f, s = r["family"], r["side"]
        transcript = sources["transcripts"][f]
        key = sources["keys"][f][s]
        case = f"C{f+1:02d}-T{key['target']+1:02d}"
        visible, covered, wrong = reconstruct_view(transcript, key, r["arm"], sources["actions"][f]["captures"][s])
        previous = prior[case, r["arm"]]
        require((covered, wrong) == (previous["complete_context"], previous["wrong_anchor"]), f"Prior span mismatch {case}")
        rid = r["reader_id"]
        packet, returned = workers[r["reader"]]
        require(packet[rid,] == {"id": rid, **visible}, f"Different material shown to reader {rid}")
        answer = returned[rid,]
        require(set(answer) == {"id", "fact", "context"} and
                all(isinstance(answer[k], str) and answer[k].strip() for k in ("fact", "context")), f"Invalid response {rid}")
        judges = {}
        labels = {}
        for panel in PANELS:
            worker = r["panels"][panel]
            jid = worker["id"]
            packet, returned = workers[worker["worker"]]
            expected = {"id": jid, "transcript": transcript, "target_position": key["target"],
                        "reference": {"fact": key["fact_answer"], "context": key["context_answer"]},
                        "reader_view": visible, "response": {"fact": answer["fact"], "context": answer["context"]}}
            require(packet[jid,] == expected, f"Incorrect original source, view or first answer in {jid}")
            judges[panel] = returned[jid,]
            labels[panel] = judgement(judges[panel], covered)
        entry = {"id": r["id"], "case": case, "arm": r["arm"], "policy": r["policy"],
                 "strict_span": covered, "wrong_anchor": wrong, "response": answer, "judges": judges}
        calculated.append((entry, labels))
        evidence_rows.append(entry)
        failed = {panel: label[0] for panel, label in labels.items() if covered != (label[0] == "grounded")}
        if failed:
            mismatch.append({"trial_id": r["id"], "target": case, "policy": r["policy"], "arm": r["arm"],
                             "prior_span": covered, "differing_panel_outcomes": failed})
    require(index_by(evidence_rows, ["id"], "audit results") == index_by(read("evidence/rows.json"), ["id"], "published rows"),
            "Published row joins differ from archived first returns")
    published = read("evidence/summary.json")
    groups = [(("overall",), calculated)]
    cells = {}
    for policy in POLICIES:
        cohort = [(r, j) for r, j in calculated if r["policy"] == policy]
        groups.append((("by_policy", policy), cohort))
        cells[policy] = {}
        for arm in ARMS:
            subset = [(r, j) for r, j in cohort if r["arm"] == arm]
            groups.append((("cells", policy, arm), subset))
            cells[policy][arm] = {p: {k: sum(j[p][1][k] for _, j in subset)
                                      for k in ("fact_grounded", *OUTCOMES)} for p in PANELS}
    for arm in ARMS:
        groups.append((("by_arm", arm), [(r, j) for r, j in calculated if r["arm"] == arm]))
    for path, group in groups:
        official = published
        for key in path:
            official = official[key]
        require(summarize_group(group) == official, "Published aggregate differs: " + "/".join(path))
    receipt_files = ["design/freeze.json", "evidence/remote-seal.json", "evidence/transport.jsonl",
                     "evidence/rows.json", "evidence/summary.json", str(PRIOR / "rows.json"), "verify_independent.py"]
    return {"status": "pass", "replay": "python verify_independent.py",
            "scope": "Checks recorded first-response labels and joins. Does not re-adjudicate the panel opinions.",
            "evidence_sha256": {path: sha(path) for path in receipt_files},
            "counts": {"original_reader_responses": len(rows), "judge_labels_joined_to_original_source_and_view": 2 * len(rows),
                       "distinct_sessions": len(workers), "reader_sessions": 16, "judge_sessions_per_panel": 4,
                       "distinct_source_targets": 16, "prior_target_view_combinations": len(ARMS) * 16,
                       "reader_batches_with_twins": 0, "duplicate_target_policy_view_conditions": 0,
                       "published_aggregate_groups_checked": len(groups)},
            "cell_totals_per_panel": cells, "overall_totals_per_panel": summarize_group(calculated)["judges"],
            "span_vs_grounded_mismatches": sorted(mismatch, key=lambda row: (row["policy"], row["arm"], row["target"]))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the receipt after all checks pass")
    args = parser.parse_args()
    receipt = json.dumps(audit(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if args.write:
        RECEIPT.write_text(receipt, encoding="utf-8")
    else:
        require(RECEIPT.read_text(encoding="utf-8") == receipt, "Independent receipt differs from replay")
    print("Verified 128 first responses, 256 source-linked labels, and 15 published aggregate groups.")
