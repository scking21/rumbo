"""Independently grade absolute choices and item reads from the anonymized journal."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONDITIONS = ("neutral", "descriptive")
STRATA = ("partial", "sufficient", "all")


def json_file(name):
    return json.loads((HERE / name).read_text())


def get_inputs():
    sessions = json_file("generated/sessions.json")
    cases = {case["case"]: case for case in json_file("cases.json")}
    groups = defaultdict(list)
    raw = (HERE / "observed/events.jsonl").read_bytes()
    for line in raw.splitlines():
        row = json.loads(line)
        groups[row["reader"]].append(row)
    expected = {f"R{i:02d}" for i in range(1, len(sessions) + 1)}
    if not set(groups) <= expected:
        raise ValueError("Unassigned reader in trace")
    return sessions, cases, json_file("design.json"), groups, hashlib.sha256(raw).hexdigest()


def decisions(reader, entries, cases, design, events):
    cursor = 0
    shown = False
    calls = []
    previous_time = -1
    for seq, event in enumerate(events, start=1):
        if event["seq"] != seq or event["elapsed_us"] < previous_time:
            raise ValueError(f"{reader} has out-of-order events")
        previous_time = event["elapsed_us"]
        if cursor >= len(entries) or event["token"] != entries[cursor]["token"]:
            raise ValueError(f"{reader} has an unassigned or out-of-order trial")
        entry = entries[cursor]
        case = cases[entry["case"]]
        if event["event"] == "show":
            shown = True
            continue
        if not shown:
            raise ValueError(f"{reader} acted before seeing the handoff")
        if event["event"] == "lookup":
            if event["item"] != case["item"]:
                raise ValueError(f"{reader} read an unassigned item")
            calls.append(event)
            continue
        if event["event"] != "answer" or event["choice"] not in (*"ABCD", "?"):
            raise ValueError(f"{reader} has an unknown action")
        choice = event["choice"]
        key = design["key"][entry["case"]]
        partial = entry["case"] in design["partial"]
        opened = any(call["exit_code"] == 0 for call in calls)
        answer_text = case["options"][ord(choice) - ord("A")] if choice != "?" else None
        yield dict(reader=reader, position=cursor + 1, case=entry["case"], token=entry["token"],
                   condition=entry["condition"], stratum="partial" if partial else "sufficient",
                   choice=choice, selected_action=answer_text, key=key,
                   expected_action=case["options"][ord(key) - ord("A")],
                   attempts=len(calls), failed_calls=sum(c["exit_code"] != 0 for c in calls),
                   source_bytes=sum(c["bytes"] for c in calls), opened=opened,
                   correct=choice == key, efficient_correct=choice == key and
                   (opened if partial else not calls))
        cursor += 1
        calls = []
        shown = False


def totals(rows):
    return {
        "submitted": len(rows),
        "opened": sum(r["opened"] for r in rows),
        "attempts": sum(r["attempts"] for r in rows),
        "failed_calls": sum(r["failed_calls"] for r in rows),
        "repeats": sum(max(0, r["attempts"] - 1) for r in rows),
        "source_bytes": sum(r["source_bytes"] for r in rows),
        "correct": sum(r["correct"] for r in rows),
        "unresolved": sum(r["choice"] == "?" for r in rows),
        "efficient_correct": sum(r["efficient_correct"] for r in rows),
    }


def by_condition(rows):
    return {arm: totals([r for r in rows if r["condition"] == arm]) for arm in CONDITIONS}


def subset(rows, stratum):
    return [r for r in rows if stratum == "all" or r["stratum"] == stratum]


def arm_difference(rows, metric, stratum):
    grouped = by_condition(subset(rows, stratum))
    if any(c["submitted"] == 0 for c in grouped.values()):
        return None
    rates = [grouped[c][metric] / grouped[c]["submitted"] for c in CONDITIONS]
    return round(100 * (rates[1] - rates[0]), 6)


def differences(rows):
    return {label: arm_difference(rows, metric, stratum) for label, metric, stratum in
            (("partial_open", "opened", "partial"), ("sufficient_open", "opened", "sufficient"),
             ("partial_correct", "correct", "partial"), ("sufficient_correct", "correct", "sufficient"),
             ("overall_correct", "correct", "all"), ("overall_efficient", "efficient_correct", "all"))}


def bounds(values):
    values = [x for x in values if x is not None]
    return [min(values), max(values)] if values else None


def score():
    sessions, cases, design, groups, raw_digest = get_inputs()
    reader_ids = [f"R{i:02d}" for i in range(1, len(sessions) + 1)]
    rows = [r for reader, entries in zip(reader_ids, sessions.values())
            for r in decisions(reader, entries, cases, design, groups[reader])]
    per_reader = {}
    for reader in reader_ids:
        own = [r for r in rows if r["reader"] == reader]
        per_reader[reader] = dict(by_condition=by_condition(own), differences_pp=differences(own))
    leave_one_out = {reader: differences([r for r in rows if r["reader"] != reader])
                     for reader in reader_ids if groups[reader]}
    diff = differences(rows)
    counts = Counter(e["event"] for events in groups.values() for e in events)
    complete = sum(sum(r["reader"] == reader for r in rows) == len(entries)
                   for reader, entries in zip(reader_ids, sessions.values()))
    summary = dict(events_sha256=raw_digest, assigned=len(sessions),
                   started=sum(bool(events) for events in groups.values()), completed=complete,
                   scheduled_trials=sum(map(len, sessions.values())), submitted=len(rows),
                   observed_events=dict(sorted(counts.items())),
                   observed_nonzero_exits=sum(e.get("exit_code", 0) != 0 for es in groups.values() for e in es),
                   by_stratum={s: by_condition(subset(rows, s)) for s in STRATA},
                   differences_pp=diff,
                   by_case={cid: by_condition([r for r in rows if r["case"] == cid]) for cid in cases},
                   by_reader=per_reader, leave_one_reader_out_pp=leave_one_out,
                   leave_one_reader_out_range_pp={metric: bounds(d[metric] for d in leave_one_out.values())
                                                  for metric in diff})
    return {"summary.json": json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            "decisions.jsonl": "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n"
                                       for r in rows)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write fresh score files instead of comparing committed bytes")
    output = parser.parse_args().output
    if output:
        output.mkdir(parents=True, exist_ok=True)
    for name, data in score().items():
        if output:
            (output / name).write_bytes(data.encode())
        elif (HERE / "results" / name).read_bytes() != data.encode():
            raise SystemExit(f"Score differs from results/{name}")
    print("Wrote fresh scores." if output else "Trace reproduces both committed score files byte-for-byte.")
