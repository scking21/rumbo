"""Independent, read-only checks on the published extension. Run with python -B."""
import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import re
import sys
import unicodedata


def load(path):
    return json.loads(path.read_bytes())


def words(text):
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def check_native(root):
    sys.path.insert(0, str(root / "program"))
    from score import axis_matches
    cases = {c["id"]: c for c in load(root / "input/cases.json")}
    gold = {r["id"]: r for r in load(root / "reference/gold.json")}
    matched = []
    copied_questions = []
    for case_id, case in cases.items():
        row = gold[case_id]
        choices = case["independent"]["options"]
        literal = [k for k, v in choices.items() if words(v) in words(case["handoff"])]
        if literal == [row["independent"]]:
            matched.append(case_id)
        if row["action"] == "ask" and axis_matches(case["question"], row["axis_terms"]):
            copied_questions.append(case_id)

    counts = defaultdict(Counter)
    deltas = defaultdict(list)
    for desk in load(root / "registration/plan.json"):
        arm = "ordinary" if desk["policy"] == 1 else "evidence_aware"
        events = (root / "desks" / desk["desk"] / "events.jsonl").read_text().splitlines()
        by_case = defaultdict(list)
        for raw in events:
            event = json.loads(raw)
            if event["kind"] == "lookup":
                by_case[event["id"]].append(event)
                counts[arm]["lookups"] += 1
            if event["kind"] == "submit" and event["status"] == "accepted":
                counts[arm]["accepted"] += 1
        for case_id, looks in by_case.items():
            refs = gold[case_id]["decisive_sources"]
            if looks[0]["source_id"] in refs:
                counts[arm]["decisive_first"] += 1
            if len(looks) == 2:
                a, b = [datetime.fromisoformat(e["utc"]) for e in looks]
                deltas[arm].append(round((b - a).total_seconds(), 6))
    return {
        "n_cases": len(cases),
        "unique_literal_secondary_correct": len(matched),
        "copied_public_question_passes_axis": len(copied_questions),
        "unique_literal_secondary_correct_ids": sorted(matched),
        "copied_public_question_passes_axis_ids": sorted(copied_questions),
        "observed": counts,
        "seconds_between_pair_of_source_opens": {k: sorted(v) for k, v in deltas.items()},
    }


def check_clarification(root):
    assignment = load(root / "assignment.json")
    gold = load(root / "key/gold.json")
    keyed = {r["id"]: r for r in gold}
    open_by_case = {r["case_id"]: r for r in gold if r["action"] == "ask"}
    counts = Counter()
    by_condition = defaultdict(Counter)
    for p in sorted((root / "packets").glob("*.json")):
        raw = load(root / "responses" / (p.stem + ".raw"))
        for case, actual in zip(load(p), raw):
            ids = assignment[case["id"]]
            target = keyed[ids["reply_id"]] if ids["reply_id"] else open_by_case[ids["case_id"]]
            literal = [k for k, v in case["independent_task"]["options"].items()
                       if words(v) in words(case["handoff"])]
            counts["unique_literal_secondary_correct"] += int(literal == [target["independent"]])
            if target["action"] == "ask":
                q = unicodedata.normalize("NFKC", case["clarification_to_requester"]).casefold()
                passes = all(any(t.casefold() in q for t in group) for group in target["axis_terms"])
                counts["open_presentations"] += 1
                counts["copied_public_question_passes_axis"] += int(passes)
                counts["verbatim_copy_in_actual_question"] += int(
                    actual["question"] == case["clarification_to_requester"])
            condition = "withheld" if not ids["reply_id"] else ("nonanswer" if target["action"] == "ask" else "resolving")
            by_condition[p.stem][condition] += 1
            counts["presentations"] += 1
    return {"counts": counts, "conditions_per_reader": by_condition}


def check_open(root):
    key = load(root / "freeze/key.json")
    allocation = load(root / "freeze/allocation.json")["readers"]
    evidence = defaultdict(Counter)
    for desk, assignment in allocation.items():
        counts = evidence[assignment["arm"]]
        for e in load(root / "evidence" / desk / "receipts.json")["events"]:
            counts[e["op"] + "_commands"] += 1
            if e["op"] == "readback":
                counts["readback_rows"] += len(e["data"])
            if e["op"] == "submit":
                counts["envelopes"] += len(e["data"]["items"])
    return {
        "branches": len(key),
        "distinct_initial_record_identities": len({r["initial"]["id"] for r in key.values()}),
        "per_arm_database_events": evidence,
    }


def check_citation(root):
    sys.path[:0] = [str(root), str(root.parent / "source-attribution")]
    from candidate import read_choice
    from experiment import Note, View
    groups = load(root / "independent.json")["by_group"]
    source = next(c for c in load(root / "holdout/cases.json") if c["id"] == "CR10")
    note = next(Note(**r) for r in source["notes"] if r["ref"] == "N191")
    polys = ("recent", "unrestricted_index", "scoped_index")
    probe = {}
    for speaker in (note.speaker, source["requester"]):
        changed = replace(note, speaker=speaker)
        view = View(source["requester"], source["today"], (source["project"],), source["project"],
                    "draft", source["request"], (), (changed,))
        probe[speaker] = {}
        for p in polys:
            answer = read_choice(view, p)
            probe[speaker][p] = {"action": answer.action, "sources": list(answer.sources)}
    return {
        "registered_natural_correct_of_five": {
            p: sum(v[p]["correct"] for g, v in groups.items() if g.startswith("natural_"))
            for p in polys
        },
        "off_register_probe_CR10_one_note": {"text": note.text, "requester": source["requester"],
                                              "action_by_note_speaker": probe},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path(__file__).resolve().parent.parent,
                        help="Extension directory, defaults to the parent of this audit directory")
    base = parser.parse_args().root.resolve()
    print(json.dumps({
        "native_readers": check_native(base / "native-readers"),
        "clarification_turn": check_clarification(base / "clarification-turn"),
        "open_parameters": check_open(base / "open-parameters"),
        "citation_repair": check_citation(base / "citation-repair"),
    }, indent=2, sort_keys=True))
