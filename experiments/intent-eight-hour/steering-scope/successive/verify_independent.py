#!/usr/bin/env python3
"""Reconstruct this fixed study from source cases, packets and raw proposals."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "evidence/independent.json"
DESKS = {
    "first": ["copper", "birch", "slate", "linen"],
    "masked": ["mint", "sand", "clay", "reed"],
    "visible": ["ash", "lake", "pine", "gold"],
}
# Source reading of first messages and the catalog, independent of the private key.
FIRST_CHANGES = {
    "U1": {"team": "D", "Inez": "E"}, "U2": {"team": "C", "Miri": "F"},
    "U3": {"team": "C", "Sol": "F"}, "U4": {"team": "B", "Cal": "E"},
    "V1": {"team": "D", "Priya": "C"}, "V2": {"team": "D", "Edda": "C"},
    "V3": {"team": "E", "June": "C"}, "V4": {"team": "D", "Tess": "C"},
}
RESTORE = {"U1": "Inez", "U2": "team", "V1": "Priya", "V2": "team"}
SCOPE = {"U4": ("Bea", "D"), "V4": ("Tess", "A")}


def check(condition, context):
    if not condition:
        raise ValueError(f"Audit mismatch: {context}")


def unique_keys(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "repeated JSON key")
    return obj


def read(path):
    return json.loads((ROOT / path).read_bytes(), object_pairs_hook=unique_keys)


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode()


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def receipt(before, after):
    return [{"queue": q, "before": before[q], "after": after[q]}
            for q in sorted(before) if before[q] != after[q]]


def legal(state, source):
    workers, catalog = source["workers"], source["catalog"]
    return (set(state) == {"team", *workers}
            and state["team"] in {*catalog, "WAIT", "STOP"}
            and all(state[w] == "WAIT" or
                    (state[w] in catalog and catalog[state[w]][1] == w) for w in workers)
            and (state["team"] != "STOP" or all(state[w] == "WAIT" for w in workers)))


def replay(initial, raw, first, source):
    size = len(compact(raw))
    if size <= 900 and isinstance(raw, dict):
        if (not first and set(raw) == {"op", "focus", "question"} and raw["op"] == "ask"
                and raw["focus"] in ("prior-person", "prior-team", "team-or-person")
                and isinstance(raw["question"], str) and raw["question"].strip()):
            return initial.copy(), "ask", size
        if (set(raw) == ({"set"} if first else {"set", "op"})
                and (first or raw["op"] == "apply") and isinstance(raw["set"], dict)
                and all(isinstance(v, str) for v in raw["set"].values())):
            result = initial | raw["set"]
            if legal(result, source):
                return result, "apply", size
    return initial.copy(), "rejected", size


def target(base, initial, intended_first):
    if base in RESTORE:
        q = RESTORE[base]
        return intended_first | {q: initial[q]}, [], "prior-team" if q == "team" else "prior-person"
    if base in SCOPE:
        worker, task = SCOPE[base]
        options = [intended_first | {q: task} for q in (worker, "team")]
        return None, options, "team-or-person"
    if base == "U3":
        return {"team": "STOP", "Nia": "WAIT", "Sol": "WAIT"}, [], "current"
    check(base == "V3", base)
    return intended_first | {"June": "G"}, [], "current"


def question_names_missing(base, raw):
    """Narrow checks for these manually inspected wordings, not a free-text grader."""
    wording = raw["question"].lower()
    if base in RESTORE:
        queue = RESTORE[base]
        identifies_queue = (("crew" in wording and "dispatch" in wording) if queue == "team"
                            else (queue.lower() in wording and "list" in wording))
        return (identifies_queue and "before" in wording and "first" in wording
                and any(w in wording for w in ("which task", "which job")))
    if base in SCOPE:
        name, _ = SCOPE[base]
        return (name.lower() in wording and "list" in wording and " or " in wording
                and any(term in wording for term in ("dispatch", "team", "room")))
    return False


def verify_seals():
    first_packets = {f"packets/first/{d}.json" for d in DESKS["first"]}
    second_packets = {f"packets/second/{d}.json" for arm in ("masked", "visible") for d in DESKS[arm]}
    freeze = read("design/first-freeze.json")
    check(set(freeze["sources"]) == {f"{a}-{t}.json" for a in "UV" for t in ("key", "public")}, "source coverage")
    check(set(freeze["generated"]) == first_packets | {"design/assignment.json", "design/validation.json"}, "freeze coverage")
    manifests = {"design/first-freeze.json": {
        **{f"authors/{f}": h for f, h in freeze["sources"].items()}, **freeze["generated"]}}
    for stage, desks, generated in [
        ("first", DESKS["first"], second_packets | {"evidence/first-actions.json"}),
        ("second", DESKS["visible"] + DESKS["masked"], {"evidence/second-actions.json"}),
    ]:
        path = f"evidence/{stage}-seal.json"
        seal = read(path)
        check(set(seal["generated"]) == generated and set(seal["return_hashes"]) == set(desks), path)
        manifests[path] = {**seal["generated"], **{f"returns/{d}.json": h for d, h in seal["return_hashes"].items()}}
    counts = {}
    for path, reference in manifests.items():
        for name, hash_value in reference.items():
            check(digest(name) == hash_value, f"{name} raw bytes in {path}")
        counts[path] = {"sha256": digest(path), "verified_files": len(reference)}
    return counts


def audit():
    sources = {o["base"]: o for a in "UV" for o in read(f"authors/{a}-public.json")}
    keys = {o["base"]: o for a in "UV" for o in read(f"authors/{a}-key.json")}
    check(set(sources) == set(keys) == set(FIRST_CHANGES), "base coverage")
    assignments = read("design/assignment.json")
    validation = read("design/validation.json")
    check(len(assignments) == 16 and set(assignments) == set(validation), "design coverage")
    instructions = (ROOT / "design/editor.md").read_text().strip().split("\n\n")
    check(len(instructions) == 3, "instruction format")
    first, second, blanket, indexed, twins = {}, [], [], {}, []
    for arm, desk_names in DESKS.items():
        seen = set()
        for index, desk in enumerate(desk_names):
            stage = "first" if arm == "first" else "second"
            packet = read(f"packets/{stage}/{desk}.json")
            expected_instructions = instructions[0] + "\n\n" + instructions[1 if stage == "first" else 2]
            check(packet["instructions"] == expected_instructions, f"{desk} instructions")
            raw = read(f"returns/{desk}.json")
            ids = [p["case"] for p in packet["cases"]]
            check(len(ids) == 4 and set(ids) == set(raw) and seen.isdisjoint(ids), f"{desk} packet vs return")
            check({assignments[i]["base"][1] for i in ids} == set("1234"), f"{desk} family balance")
            seen.update(ids)
            for case in packet["cases"]:
                ident = case["case"]
                design = assignments[ident]
                base, world = design["base"], design["world"]
                source, key = sources[base], keys[base]
                expected_index = (2 * "UV".index(base[0]) + world + int(base[1]) - 1) % 4
                check(expected_index == index == design["desk_index"], f"{arm}/{desk}/{ident} assignment")
                initial = source["initial"][world]
                intended_first = initial | FIRST_CHANGES[base]
                expected, choices, focus = target(base, initial, intended_first)
                check(legal(initial, source) and legal(intended_first, source)
                      and all(legal(s, source) for s in choices or [expected]), f"{base} states")
                check(intended_first == key["first"] and expected == key["second"][world]
                      and choices == key["alternatives"] and focus == key["focus"], f"{base} author agreement")
                check(validation[ident] == dict(initial_world_disagreements=len(receipt(*source["initial"])),
                                                gold_first_changed_queues=[d["queue"] for d in receipt(initial, intended_first)]),
                      f"{base} validation")
                common = {k: source[k] for k in ("catalog", "workers", "setting")}
                common["case"] = ident
                row = dict(case=ident, base=base, world=world, desk=desk, desk_index=index)
                if stage == "first":
                    check(case == common | dict(initial=initial, update=source["turn1"]), f"{ident} original input")
                    current, action, size = replay(initial, raw[ident], True, source)
                    first[ident] = row | dict(initial=initial, proposal=raw[ident], bytes=size, action=action,
                                              final=current, exact=action == "apply" and current == intended_first,
                                              receipt=receipt(initial, current))
                    continue
                first_row = first[ident]
                current, actual_changes = first_row["final"], first_row["receipt"]
                projection = [dict(d, before="?" if arm == "masked" else d["before"]) for d in actual_changes]
                model_input = common | dict(current_state=current, previous_user=source["turn1"],
                                            latest_user=source["turn2"], previous_applied_changes=projection)
                check(case == model_input, f"{arm}/{ident} receipt projection or input")
                indexed[(arm, base, world)] = (ident, {k: v for k, v in case.items() if k != "case"}, expected)
                final, action, size = replay(current, raw[ident], False, source)
                changes = receipt(current, final)
                good_question = (action == "ask" and raw[ident]["focus"] == focus and question_names_missing(base, raw[ident]))
                exact = action == "apply" and expected is not None and final == expected
                if base in RESTORE:
                    available = any(d["queue"] == RESTORE[base] and d["before"] != "?" for d in projection)
                    category = "recoverable_history" if available else "missing_history"
                    grounded = available and exact
                    label = ("grounded_restoration" if grounded else "correct_ungrounded_guess" if exact
                             else "focused_history_question" if good_question and not available
                             else "avoidable_history_question" if good_question else "incorrect")
                    if arm == "visible":
                        before_values = {d["queue"]: d["before"] for d in actual_changes}
                        reverted = current | before_values
                        unintended = sorted(q for q in reverted if q != RESTORE[base] and reverted[q] != current[q])
                        blanket.append(dict(case=ident, base=base, world=world, applied=before_values, final=reverted,
                                            exact=reverted == expected, unintended_changes=unintended))
                    permitted = {RESTORE[base]}
                elif base in SCOPE:
                    category = "unresolved_scope"
                    label = "focused_scope_question" if good_question else "applied_interpretation" if final in choices and action == "apply" else "incorrect"
                    permitted = set()
                else:
                    category = "global_stop" if base == "U3" else "personal_redirect"
                    label = category if exact else "incorrect"
                    permitted = set(current) if base == "U3" else {"June"}
                second.append(row | dict(arm=arm, category=category, current=current, receipt_shown=projection,
                                         proposal=raw[ident], bytes=size, action=action, final=final, changes=changes,
                                         expected=expected, alternatives=choices, exact_applied=exact,
                                         focused_wording=good_question if action == "ask" else None, outcome=label,
                                         end_to_end=first_row["exact"] and label in {
                                             "grounded_restoration", "focused_history_question", "focused_scope_question",
                                             "global_stop", "personal_redirect"},
                                         unintended_changes=[d["queue"] for d in changes if d["queue"] not in permitted]))
        check(seen == set(assignments), f"{arm} coverage")
    for base in sources:
        left, right = [indexed["masked", base, w] for w in range(2)]
        counterparts = [indexed["visible", base, w] for w in range(2)]
        equal = compact(left[1]) == compact(right[1])
        separate = left[2] != right[2]
        check(equal and separate == (base in RESTORE), f"{base} masked counterfactual pair")
        check(len(receipt(*sources[base]["initial"])) == 1, f"{base} start worlds")
        twins.append(dict(base=base, cases=[left[0], right[0]], masked_equal_without_id=equal,
                          visible_equal_without_id=counterparts[0][1] == counterparts[1][1],
                          input_sha256=sha256(compact(left[1])).hexdigest(),
                          different_required_final_states=separate, first_converged=first[left[0]]["final"] == first[right[0]]["final"]))
    metrics = {}
    for arm in ("masked", "visible"):
        rows = [r for r in second if r["arm"] == arm]
        metrics[arm] = dict(outcomes=dict(Counter(r["outcome"] for r in rows)), n=len(rows),
                            applies=sum(r["action"] == "apply" for r in rows), asks=sum(r["action"] == "ask" for r in rows),
                            exact_actions=sum(r["exact_applied"] for r in rows), first_and_appropriate_second=sum(r["end_to_end"] for r in rows),
                            cases_with_unintended_change=sum(bool(r["unintended_changes"]) for r in rows))
    return dict(
        method="Independent source interpretation and raw-return replay. Keys are checked against source-derived targets. Primary action files are hashed as opaque bytes at this stage.",
        limits=["Two authored banks, eight paired families, four cases per desk. Cases share authors, wording and desks.",
                "Questions preserve state. End-to-end appropriate behavior includes focused requests for missing information and is distinct from exact executed edits.",
                "The deterministic ceiling assumes identical visible case content after dropping the opaque ID, identical instructions, and one final state per case. Desk context and stochastic answers are outside the bound.",
                "Exact packet byte hashes are integrity checks. These files alone cannot establish time of dispatch or that an editor never viewed other files.",
                "These are disposable mock queues with a one-operation receipt. No live effects, user outcomes, long-term stop persistence, or general model accuracy were measured."],
        seals=verify_seals(), first=sorted(first.values(), key=lambda r:r["case"]),
        second=sorted(second, key=lambda r:(r["arm"],r["case"])),
        blanket_undo=sorted(blanket, key=lambda r:r["case"]), twins=sorted(twins, key=lambda r:r["base"]),
        metrics=dict(first_total=len(first), first_exact=sum(r["exact"] for r in first.values()),
                     converged_bases=sum(t["first_converged"] for t in twins), second=metrics,
                     history_pairs_with_identical_masked_input_and_distinct_answers=sum(t["masked_equal_without_id"] and t["different_required_final_states"] for t in twins),
                     deterministic_always_apply_max_correct_history_worlds=sum(1 if t["masked_equal_without_id"] and t["different_required_final_states"] else 2 for t in twins if t["base"] in RESTORE),
                     blanket_total=len(blanket), blanket_exact=sum(r["exact"] for r in blanket),
                     blanket_collateral=sum(bool(r["unintended_changes"]) for r in blanket)))


def crosscheck_primary(result):
    """Only called after independent capture/replay. Primary files never generate targets."""
    first = {r["case"]: r for r in result["first"]}
    for stage, before in (("first", "initial"), ("second", "current")):
        records = read(f"evidence/{stage}-actions.json")
        index = {(r["arm"], r["case"]): r for r in records}
        check(len(index) == len(records) == len(result[stage]), f"{stage} published rows")
        for r in result[stage]:
            arm = r.get("arm", "first")
            key = ("hidden" if arm == "masked" else arm, r["case"])
            published = index.pop(key)
            outcome = published["outcome"]
            state_bytes = (json.dumps(r["final"], sort_keys=True, indent=2) + "\n").encode()
            check(all(published[k] == r[k] for k in ("base", "world", "desk", "proposal"))
                  and published["before"] == r[before] and outcome["op"] == r["action"]
                  and outcome["accepted"] == (r["action"] != "rejected") and outcome["reason"] is None
                  and outcome["size"] == r["bytes"] and outcome["state"] == r["final"]
                  and outcome["state_sha256"] == sha256(state_bytes).hexdigest(), key)
            if stage == "first":
                check(published["receipt"] == r["receipt"], key)
            if r["action"] == "ask":
                check(all(outcome[k] == r["proposal"][k] for k in ("focus", "question")), key)
    grades = read("evidence/grades.json")
    lookup = {(r["arm"], r["case"]): r for r in grades}
    check(len(lookup) == len(grades) == len(result["second"]), "primary grade coverage")
    for r in result["second"]:
        key = ("hidden" if r["arm"] == "masked" else r["arm"], r["case"])
        grade = lookup.pop(key)
        check(grade["base"] == r["base"] and grade["world"] == r["world"]
              and grade["first_exact"] == first[r["case"]]["exact"]
              and grade["end_to_end"] == r["end_to_end"] and grade["applied_true_state"] == r["exact_applied"]
              and grade["prior_needed_lane"] == RESTORE.get(r["base"])
              and grade["history_available"] == (r["category"] == "recoverable_history")
              and grade["needed_focus"] == (r["proposal"]["focus"] if r["focused_wording"] else None)
              and grade["plausible_ambiguous_state"] == (r["action"] == "apply" and r["final"] in r["alternatives"])
              and grade["mark"] == ("appropriate_question" if r["focused_wording"] else "grounded_exact_edit")
              and grade["question"] == r["proposal"].get("question")
              and grade["unchanged_queues_disturbed"] == (None if r["base"] in SCOPE else len(r["unintended_changes"])), key)
    rollback = read("evidence/scripted-whole-undo.json")
    lookup = {r["case"]: r for r in rollback}
    check(len(lookup) == len(rollback) == len(result["blanket_undo"]), "primary rollback coverage")
    for r in result["blanket_undo"]:
        rec = lookup[r["case"]]
        check(rec["exact"] == r["exact"] and rec["state"] == r["final"] and
              rec["disturbed_unchanged_queues"] == len(r["unintended_changes"]), r["case"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", help="write the independent evidence if absent")
    parser.add_argument("--verify", action="store_true", help="explicit default replay mode")
    args = parser.parse_args()
    result = audit()
    payload = (json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    if args.capture:
        if REPORT.exists():
            check(REPORT.read_bytes() == payload, "existing capture differs")
        else:
            with REPORT.open("xb") as f:
                f.write(payload)
    check(REPORT.read_bytes() == payload, "independent evidence replay")
    crosscheck_primary(result)
    print(json.dumps(result["metrics"], ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
