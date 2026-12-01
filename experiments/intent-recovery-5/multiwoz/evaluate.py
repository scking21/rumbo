#!/usr/bin/env python3
"""Replay the registered MultiWOZ 2.2 final-slot evidence test with Python's standard library."""
import argparse
import hashlib
import importlib.util
import json
import re
import urllib.request
from collections import defaultdict
from pathlib import Path


REV = "fe0c8e65cfcd8462bd33c86e35f21addc84ca82b"
TEST_URL = f"https://raw.githubusercontent.com/budzianowski/multiwoz/{REV}/data/MultiWOZ_2.2/test/"
SHARDS = {
    "dialogues_001.json": "d6f43876cf130fdb2dfa8f96bc056b0995354137f02122e004925d01264ed386",
    "dialogues_002.json": "89af95d8f596a448e733d59b31be78f1dd1632eddd99d5cb298a3fcb1ac9d185",
}
CANDIDATE_SHA = "c6bf7731c29da7809bd49aeda07eabd996a18997db5fa6921f26f374c9c5d581"
LIMIT = 1500
ARMS = ("capture_source", "all_role_tail", "user_only_tail", "full_dialogue")
SKIP = {"", "none", "dontcare", "not mentioned"}
QUERY_FIELDS = {
    "name": "name", "food": "type of food", "booktime": "booking time",
    "arriveby": "arrival deadline", "leaveat": "departure time",
    "destination": "destination", "departure": "starting point",
    "department": "department",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize(value):
    return " ".join(value.casefold().split())


def download(directory):
    directory.mkdir(parents=True, exist_ok=True)
    files = []
    for name, expected in SHARDS.items():
        path = directory / name
        if path.is_file():
            body = path.read_bytes()
        else:
            with urllib.request.urlopen(TEST_URL + name, timeout=45) as response:
                body = response.read()
        require(digest(body) == expected, f"Checksum mismatch for {name}")
        if not path.exists():
            path.write_bytes(body)
        files.append(path)
    return files


def candidate(path):
    require(digest(path.read_bytes()) == CANDIDATE_SHA, "Frozen candidate hash mismatch")
    spec = importlib.util.spec_from_file_location("multidialogue_capture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.render


def json_text(value):
    encoded = json.dumps(value, ensure_ascii=False)
    return "".join(ch if ch.isprintable() else json.dumps(ch)[1:-1] for ch in encoded)


def spans_and_state(turn):
    state = {}
    spans = defaultdict(set)
    utterance = turn["utterance"]
    for frame in turn["frames"]:
        for slot, values in frame["state"]["slot_values"].items():
            require(slot not in state, "Duplicate slot in a USER turn")
            vals = {normalize(v) for v in values}
            if vals and not vals.intersection(SKIP):
                state[slot] = vals
        for annotation in frame["slots"]:
            i, j, v = (annotation.get(key) for key in ("start", "exclusive_end", "value"))
            if ("copy_from" not in annotation and isinstance(i, int) and isinstance(j, int)
                    and isinstance(v, str) and 0 <= i < j <= len(utterance) and utterance[i:j] == v):
                spans[annotation["slot"]].add(normalize(v))
    return int(turn["turn_id"]), state, spans


def labels(turns):
    users = [spans_and_state(t) for t in turns if t["speaker"] == "USER"]
    if not users:
        return {}
    result = {}
    for slot, values in users[-1][1].items():
        start = len(users)
        while start and values.intersection(users[start - 1][1].get(slot, set())):
            start -= 1
        final_ids = {i for i, _, spans in users[start:] if spans[slot] & values}
        if not final_ids:
            continue
        old_ids = {i for i, state, spans in users[:start] if state.get(slot) and not (state[slot] & values)
                   and state[slot] & spans[slot]}
        result[slot] = (final_ids, old_ids)
    return result


def source(turns):
    entries = []
    lines = []
    for n, turn in enumerate(turns):
        require(int(turn["turn_id"]) == n, "Unexpected corpus turn numbering")
        role = {"USER": "user", "SYSTEM": "assistant"}[turn["speaker"]]
        words = turn["utterance"]
        entries.append({"role":role, "content":words})
        lines.append(f"{n + 1} {role}: " + json_text(words))
    return entries, lines


def tail(lines):
    kept = []
    used = 0
    for line in reversed(lines):
        cost = len(line) + bool(kept)
        if used + cost > LIMIT:
            break
        kept.append(line)
        used += cost
    return "\n".join(reversed(kept))


def shown_user_ids(view, turns):
    found = set()
    for line in view.splitlines():
        row = re.fullmatch(r"(\d+) (user|assistant): (.*)", line)
        if row:
            idx = int(row[1]) - 1
            require(0 <= idx < len(turns), "Turn index out of bounds")
            msg = turns[idx]
            require(row[2] == msg["role"] and json.loads(row[3]) == msg["content"], "Attribution error")
            if row[2] == "user":
                found.add(idx)
    return found


def question_for(slot):
    domain, field = slot.split("-", 1)
    field = QUERY_FIELDS.get(field, field)
    return f"What {field} did the user specify for the {domain}?"


def grade(dialogue, render):
    turns = dialogue["turns"]
    eligible = labels(turns)
    if not eligible:
        return [], 0
    did = dialogue["dialogue_id"]
    def ordering(slot):
        return digest(f"mw22-span-v1|{did}|{slot}".encode("utf-8"))
    chosen = min(eligible, key=ordering)
    targets = {chosen} | {slot for slot, (_, old) in eligible.items() if old}
    entries, lines = source(turns)
    u_lines = [line for line, entry in zip(lines, entries) if entry["role"] == "user"]
    full = "\n".join(lines)
    baseline_ids = {arm:shown_user_ids(v, entries) for arm, v in (
        ("all_role_tail",tail(lines)), ("user_only_tail",tail(u_lines)), ("full_dialogue",full))}
    rows = []
    for slot in sorted(targets):
        final_ids, old_ids = eligible[slot]
        view = render({}, question_for(slot), LIMIT, turns=entries)
        require(len(view) <= LIMIT, "Source view exceeds budget")
        shown = dict(baseline_ids, capture_source=shown_user_ids(view,entries))
        row = dict(dialogue_id=did, slot=slot, primary=slot==chosen,
                   all_role_over_budget=len(full)>LIMIT, user_only_over_budget=len("\n".join(u_lines))>LIMIT,
                   final_user_turn_ids=sorted(final_ids), earlier_disjoint_user_turn_ids=sorted(old_ids))
        row["final_evidence"] = {a:bool(shown[a] & final_ids) for a in ARMS}
        if old_ids:
            row["both_states_evidence"] = {a:bool(shown[a] & final_ids and shown[a] & old_ids) for a in ARMS}
        rows.append(row)
    return rows, len(eligible)


def summarize(rows, field):
    def paired(other):
        c = [r[field] for r in rows]
        return dict(capture_only=sum(s["capture_source"] and not s[other] for s in c),
                    comparator_only=sum(s[other] and not s["capture_source"] for s in c),
                    both=sum(s[other] and s["capture_source"] for s in c),
                    neither=sum(not s[other] and not s["capture_source"] for s in c))
    return dict(cases=len(rows), retained={a:sum(r[field][a] for r in rows) for a in ARMS},
                paired_vs_tail={a:paired(a) for a in ("all_role_tail","user_only_tail")})


def apportion(rows, field):
    return {k:summarize([r for r in rows if k=="all" or r[k]], field)
            for k in ("all","all_role_over_budget","user_only_over_budget")}


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--cache", required=True, type=Path, help="Private, untracked corpus cache directory")
    arg.add_argument("--candidate", required=True, type=Path, help="Path to the frozen capture.py")
    arg.add_argument("--out", required=True, type=Path, help="Result directory for counts and identifiers")
    args = arg.parse_args()
    render = candidate(args.candidate)
    result = []
    total = 0
    eligible_count = 0
    for path in download(args.cache):
        for dialogue in json.loads(path.read_bytes()):
            total += 1
            rows, n = grade(dialogue, render)
            eligible_count += n
            result.extend(rows)
    primary = [r for r in result if r["primary"]]
    changes = [r for r in result if "both_states_evidence" in r]
    require(len({r["dialogue_id"] for r in primary}) == len(primary), "Repeated primary dialogue")
    require(all(r["final_evidence"]["full_dialogue"] for r in result), "Gold turn missing in full dialogue")
    require(all(r["both_states_evidence"]["full_dialogue"] for r in changes), "Earlier gold turn missing")
    args.out.mkdir(parents=True, exist_ok=True)
    out = dict(source_commit=REV,frozen_candidate_sha256=CANDIDATE_SHA,limit=LIMIT,
               dialogues_in_split=total,eligible_dialogue_slots=eligible_count,
               eligible_dialogues=len(primary), change_dialogues=len({r["dialogue_id"] for r in changes}),
               primary=apportion(primary,"final_evidence"), changes_both=apportion(changes,"both_states_evidence"),
               changes_final=apportion(changes,"final_evidence"),
               primary_by_slot={s:summarize([r for r in primary if r["slot"]==s],"final_evidence")
                                for s in sorted({r["slot"] for r in primary})})
    write(args.out/"aggregate.json",out)
    with (args.out/"cases.jsonl").open("w", encoding="utf-8") as handle:
        for r in result:
            handle.write(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n")
    print(json.dumps({k:v for k,v in out.items() if k!="primary_by_slot"},indent=2))


if __name__ == "__main__":
    main()
