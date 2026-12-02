#!/usr/bin/env python3
"""Build decoder packets without loading the key, or score both handoff arms."""
import argparse
import json
import math
import os
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

CASES = tuple(f"S{n:02d}" for n in range(1, 13))
ARMS = ("prose", "fielded")
ENCODERS = ("E1", "E2", "E3", "E4")
DECODERS = ("D1", "D2")
QIDS = ("q1", "q2", "q3")
LETTERS = frozenset("ABCD")
HEADERS = ("Action:", "Constraints:", "Open questions:")
EMPTY_HANDOFF = "[No handoff available]"


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False,
                                     encoding="utf-8") as output:
        temp_path = Path(output.name)
        try:
            json.dump(value, output, indent=2, ensure_ascii=False)
            output.write("\n")
        except BaseException:
            temp_path.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_design(root):
    assignments = read_json(root / "frozen/assignments.json")
    questions = read_json(root / "frozen/questions.json")
    require(isinstance(assignments, list) and len(assignments) == len(CASES),
            "expected twelve assignment rows")
    by_case = {row["case"]: row for row in assignments}
    require(set(by_case) == set(CASES) == set(questions), "case IDs do not match")
    for case in CASES:
        row = by_case[case]
        encoders = {row[f"{arm}_encoder"] for arm in ARMS}
        decoders = {row[f"{arm}_decoder"] for arm in ARMS}
        require(len(encoders) == 2 and encoders <= set(ENCODERS) and decoders == set(DECODERS),
                f"{case}: assignments must use distinct readers across arms")
        items = questions[case]
        require(isinstance(items, list) and len(items) == 3 and
                {q["id"] for q in items} == set(QIDS), f"{case}: expected q1, q2, q3")
        for question in items:
            require(isinstance(question["prompt"], str) and question["prompt"].strip()
                    and isinstance(question["options"], dict)
                    and set(question["options"]) == LETTERS
                    and all(isinstance(option, str) and option.strip()
                            for option in question["options"].values()),
                    f"{case}/{question['id']}: invalid question")
    for arm in ARMS:
        for role, readers, count in (("encoder", ENCODERS, 3), ("decoder", DECODERS, 6)):
            observed = Counter(row[f"{arm}_{role}"] for row in assignments)
            require(observed == Counter({reader: count for reader in readers}),
                    f"unbalanced {arm} {role} assignment")
    return by_case, questions


def load_key(root):
    key = read_json(root / "frozen/key.json")
    require(set(key) == set(CASES), "key case IDs do not match")
    result = {}
    for case in CASES:
        answers = key[case]["answers"]
        require(set(answers) == set(QIDS) and
                all(isinstance(a, str) and a in LETTERS for a in answers.values()),
                f"{case}: malformed answers in key")
        result[case] = answers
    return result


def read_returns(directory, reader, assigned):
    """Keep file errors distinct from absent cases and isolate duplicate cases."""
    path = directory / f"{reader}.json"
    file_status = "ok"
    items = []
    try:
        body = read_json(path)
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            file_status = "invalid_reader_shape"
        else:
            items = body["items"]
    except FileNotFoundError:
        file_status = "missing_reader_file"
    except (ValueError, UnicodeError):
        file_status = "invalid_reader_json"

    groups = defaultdict(list)
    unexpected = Counter()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("case"), str):
            unexpected["missing_or_invalid_case_id"] += 1
        elif item["case"] not in assigned:
            unexpected["unassigned_case_id"] += 1
        else:
            groups[item["case"]].append(item)
    records = {}
    for case in sorted(assigned):
        entries = groups[case]
        if file_status != "ok":
            records[case] = (file_status, None)
        elif not entries:
            records[case] = ("missing_case", None)
        elif len(entries) != 1:
            records[case] = ("duplicate_case", None)
        else:
            records[case] = ("ok", entries[0])
    return records, {"file_status": file_status, "unexpected_records": dict(unexpected)}


def all_returns(root, design, role, readers):
    results, audit = {}, {}
    for reader in readers:
        assigned = {case for case, row in design.items()
                    if any(row[f"{arm}_{role}"] == reader for arm in ARMS)}
        results[reader], audit[reader] = read_returns(root / "runs" / f"{role}s", reader, assigned)
    return results, audit


def check_handoff(record, arm):
    status, item = record
    if status != "ok":
        return status, None, None
    if "arm" in item and item["arm"] != arm:
        return "wrong_arm", None, None
    if "handoff" not in item:
        return "missing_handoff", None, None
    if not isinstance(item["handoff"], str):
        return "invalid_handoff_type", None, None
    body = item["handoff"].strip()
    if not body:
        return "empty_handoff", None, None

    lines = body.splitlines()
    if arm == "prose":
        if len(lines) != 1 or body.startswith(HEADERS):
            return "invalid_prose_format", None, None
        words = len(body.split())
    else:
        if len(lines) != len(HEADERS):
            return "invalid_fielded_format", None, None
        fields = []
        for line, header in zip(lines, HEADERS):
            if not line.startswith(header) or not line[len(header):].strip():
                return "invalid_fielded_format", None, None
            fields.append(line[len(header):].strip())
        words = sum(len(field.split()) for field in fields)
    if words > 45:
        return "over_word_limit", words, None
    return "ok", words, body


def gather_handoffs(root, design):
    returns, audit = all_returns(root, design, "encoder", ENCODERS)
    checked = {}
    for case in CASES:
        for arm in ARMS:
            reader = design[case][f"{arm}_encoder"]
            checked[case, arm] = check_handoff(returns[reader][case], arm)
    return checked, audit


def build_packets(out, design, questions, handoffs):
    instructions = (
        "Use only each supplied handoff to answer its three decisions. Choose A, B, C or D "
        "when the handoff establishes the answer. Choose U when it leaves the answer "
        "undetermined. Work independently, without searching for other materials. Return "
        'only JSON in this shape: {"items":[{"case":"...","answers":{"q1":"...",'
        '"q2":"...","q3":"..."}}]}. Include every listed case exactly once.'
    )
    packets = {d: {"instructions": instructions, "items": []} for d in DECODERS}
    for case in CASES:
        for arm in ARMS:
            decoder = design[case][f"{arm}_decoder"]
            _, _, handoff = handoffs[case, arm]
            safe_questions = [{"id": q["id"], "prompt": q["prompt"],
                               "options": {k: q["options"][k] for k in "ABCD"}}
                              for q in questions[case]]
            packets[decoder]["items"].append(
                {"case": case, "handoff": handoff if handoff is not None else EMPTY_HANDOFF,
                 "questions": safe_questions})
    for decoder, packet in packets.items():
        write_json(out / f"{decoder}.json", packet)


def decoder_choices(record):
    status, item = record
    if status == "ok":
        if "answers" not in item:
            status = "missing_answers"
        elif not isinstance(item["answers"], dict):
            status = "invalid_answers_type"
    choices = {}
    for qid in QIDS:
        if status != "ok":
            choices[qid] = (status, None)
        elif qid not in item["answers"]:
            choices[qid] = ("missing_answer", None)
        else:
            choice = item["answers"][qid]
            if isinstance(choice, str) and choice in LETTERS | {"U"}:
                choices[qid] = ("ok", choice)
            else:
                choices[qid] = ("invalid_choice", None)
    return status, choices


def make_ledger(design, key, handoffs, decoder_returns):
    ledger = []
    for case in CASES:
        for arm in ARMS:
            encoder = design[case][f"{arm}_encoder"]
            decoder = design[case][f"{arm}_decoder"]
            encoder_status, words, _ = handoffs[case, arm]
            decoder_status, choices = decoder_choices(decoder_returns[decoder][case])
            questions = {}
            for qid, (status, choice) in choices.items():
                observed = encoder_status == "ok" and status == "ok"
                questions[qid] = {
                    "key": key[case][qid], "choice": choice, "decoder_status": status,
                    "observed": observed, "correct": observed and choice == key[case][qid],
                }
            ledger.append({
                "case": case, "arm": arm, "encoder": encoder, "decoder": decoder,
                "encoder_status": encoder_status, "content_words": words,
                "decoder_record_status": decoder_status, "questions": questions,
                "observed_complete": all(row["observed"] for row in questions.values()),
                "exact": all(row["correct"] for row in questions.values()),
            })
    return ledger


def counts(values):
    return dict(sorted(Counter(values).items()))


def item_totals(items):
    return {"correct": sum(i["correct"] for i in items), "assigned": len(items),
            "observed": sum(i["observed"] for i in items),
            "abstentions_observed": sum(i["observed"] and i["choice"] == "U" for i in items)}


def arm_report(arm_rows):
    by_q = {qid: [row["questions"][qid] for row in arm_rows] for qid in QIDS}
    items = [item for group in by_q.values() for item in group]
    return {"cases": {"exact": sum(r["exact"] for r in arm_rows),
                      "assigned": len(arm_rows),
                      "observed_complete": sum(r["observed_complete"] for r in arm_rows)},
            "items": item_totals(items),
            "items_by_question": {qid: item_totals(group) for qid, group in by_q.items()},
            "encoder_status": counts(r["encoder_status"] for r in arm_rows),
            "decoder_record_status": counts(r["decoder_record_status"] for r in arm_rows),
            "decoder_choice_status": counts(i["decoder_status"] for i in items)}


def paired_report(pairs):
    prose_only = sum(p["exact"] and not f["exact"] for p, f in pairs)
    fielded_only = sum(f["exact"] and not p["exact"] for p, f in pairs)
    discordant = prose_only + fielded_only
    tail = sum(math.comb(discordant, i) for i in range(min(prose_only, fielded_only) + 1))
    return {
        "cases": len(pairs), "prose_only_exact": prose_only, "fielded_only_exact": fielded_only,
        "both_exact": sum(p["exact"] and f["exact"] for p, f in pairs),
        "neither_exact": sum(not p["exact"] and not f["exact"] for p, f in pairs),
        "exact_two_sided_mcnemar_p": min(1.0, 2 * tail / (2 ** discordant)),
    }


def score(out, design, key, handoffs, encoder_audit, decoder_returns, decoder_audit):
    ledger = make_ledger(design, key, handoffs, decoder_returns)
    by_case_arm = {(r["case"], r["arm"]): r for r in ledger}
    pairs = [(by_case_arm[case, "prose"], by_case_arm[case, "fielded"]) for case in CASES]
    complete_pairs = [(p, f) for p, f in pairs if p["observed_complete"] and f["observed_complete"]]
    report = {
        "arms": {arm: arm_report([r for r in ledger if r["arm"] == arm]) for arm in ARMS},
        "paired_assigned": paired_report(pairs),
        "paired_both_observed_complete": paired_report(complete_pairs),
        "reader_audit": {"encoders": encoder_audit, "decoders": decoder_audit},
    }
    write_json(out / "ledger.json", ledger)
    write_json(out / "report.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("pack", "score"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--out", type=Path,
                        help="output directory; default ROOT/packets/decoders or ROOT/results")
    args = parser.parse_args()
    design, questions = load_design(args.root)
    handoffs, encoder_audit = gather_handoffs(args.root, design)
    if args.command == "pack":
        build_packets(args.out or args.root / "packets/decoders", design, questions, handoffs)
    else:
        key = load_key(args.root)
        decoder_returns, decoder_audit = all_returns(args.root, design, "decoder", DECODERS)
        score(args.out or args.root / "results", design, key, handoffs, encoder_audit,
              decoder_returns, decoder_audit)


if __name__ == "__main__":
    main()
