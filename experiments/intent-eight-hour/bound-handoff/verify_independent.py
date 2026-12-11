"""Audit sealed reader text and saved CLI receipts without the study's implementation."""
import argparse
import collections
import hashlib
import itertools
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / "evidence"
SEAL = "07f8ff7c16a577bdee071d080b37868228a4e874958662695ef338c07c0ce4b1"
ARMS = ("ordinary", "cooperative")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes())


def read_rows(name):
    return [json.loads(line) for line in (EVIDENCE / name).read_bytes().splitlines()]


def require(value, explanation):
    if not value:
        raise ValueError(explanation)


def lifecycle(action, seed):
    attempts = action["attempts"]
    require(attempts[0]["before"] == seed, "Unexpected starting state")
    for first, second in zip(attempts, attempts[1:]):
        require(first["after"] == second["before"], "Broken chain of record byte digests")
    target = [a for a in attempts if a["item"] == action["intended_item"]]
    cond = action["condition"]
    first = target[0]
    require(len(target) == (2 if cond in {"duplicate-delivery", "lost-ack-retry", "retry-after-interruption",
                                         "late-ordinary-item"} else 1), "Unexpected number of target writes")
    if cond in {"interrupted-before-commit", "retry-after-interruption"}:
        require(first["before"] == first["after"] and first["target_count"] == 0, "Failed before replacement")
    if cond in {"duplicate-delivery", "lost-ack-retry", "late-ordinary-item"}:
        require(first["before"] != first["after"] and first["target_count"] == 1, "Initial creation failed")
        retry = target[1]
        require(retry["before"] == retry["after"] and retry["target_count"] == 1, "Retry changed the record")
    if cond == "lost-ack-retry":
        require(first["result"] == "after_replace" and target[1]["result"] == "already_committed",
                "Lost acknowledgment did not reproduce the registered sequence")
    if cond == "retry-after-interruption":
        require(target[1]["before"] != target[1]["after"] and target[1]["target_count"] == 1,
                "Interrupted creation did not recover")
    return all(a["target_count"] <= 1 for a in attempts)


def inspect_packet(action, packet, items):
    target = items[action["intended_item"]]
    cond = action["condition"]
    opened = target["twin"] if cond == "wrong-valid-item-handoff" else target["item_id"]
    require(opened == action["opened_item"], "Opened item disagrees with registered condition")
    lookup = action["lookup"]
    require(action["validate"] == {"exit": 0, "stderr": "", "stdout": "RECORD_OK\n"}, "Invalid record")
    require(action["lookup_exit"] == lookup["exit"], "Inconsistent exit code")
    available = cond != "interrupted-before-commit"
    require(action["item_available"] == available, "Unexpected item availability")
    text = packet["text"]
    scopes = sorted(i["item_id"] for i in items.values() if i["scope_key"] in text)
    grade = "withheld" if not scopes else ("correct" if scopes == [target["item_id"]] else "wrong")
    if not available:
        require(lookup == {"exit": 1, "stdout": "", "stderr": "ITEM_NOT_FOUND\n"}
                and text == "No stored item was found." and action["displayed_source_sha256"] is None,
                "Missing item was represented inconsistently")
        return grade, scopes, False

    lines = lookup["stdout"].splitlines()
    require(len(lines) == 3 and lookup["exit"] == 0 and not lookup["stderr"], "Malformed CLI result")
    record = json.loads(lines[1])
    require(record["id"] == opened and record["current"], "Unexpected CLI item")
    require(record["status"] == ("uncertain" if cond == "changed-item" else "preference"),
            "Unexpected preference status")
    require(record["scope"] == "print materials" and record["summary"] == "Presentation preference",
            "Summary or scope leaks an object name")
    expected_quote = items[opened]["prompt" if cond == "rich-ordinary-record" else "quote"]
    require(record["recorded_quote"] == expected_quote, "Unexpected CLI quote")
    rendered = [f"Stored {label} — {record[field]}" for label, field in (
        ("status", "status"), ("summary", "summary"), ("scope", "scope"), ("quote", "recorded_quote"))]
    is_source = action["displayed_source_sha256"] is not None
    if is_source:
        source_items = [i for i in items.values() if digest(i["prompt"].encode()) == action["displayed_source_sha256"]]
        require(len(source_items) == 1 and action["arm"] == "cooperative"
                and action["lookup_source_verdict"] == "matched", "Displayed source lacks a unique hashed submission")
        owner = source_items[0]
        require(any(s == {"session_id": owner["session"], "prompt_id": owner["prompt_id"],
                          "text_sha256": action["displayed_source_sha256"]} for s in action["source_inventory"]),
                "Displayed submission missing from supplied inventory")
        rendered.append("Verified source submission — " + owner["prompt"])
        want = target["twin"] if cond in {"wrong-valid-creation", "wrong-valid-item-handoff"} else target["item_id"]
        require(owner["item_id"] == want, "Unexpected source owner")
    require("\n".join(rendered) == text, "Packet differs from CLI fields plus authenticated-source display")
    return grade, scopes, is_source


def audit():
    require(digest((EVIDENCE / "seal.json").read_bytes()) == SEAL, "Unrecognized seal")
    seal = read_json(EVIDENCE / "seal.json")
    for name, expected in seal["sha256"].items():
        require(digest((EVIDENCE / name).read_bytes()) == expected, "Input seal mismatch for " + name)
    items = {i["item_id"]: i for i in read_json(HERE / "design/items.json")}
    conditions = [c[0] for c in read_json(HERE / "design/conditions.json")]
    packets = {p["packet"]: p for p in read_rows("packets.jsonl")}
    actions = read_rows("actions.jsonl")
    keys = [(a["arm"], a["condition"], a["intended_item"]) for a in actions]
    require(len(keys) == len(set(keys)) == len(packets) == seal["packets"], "Duplicate or missing rows")
    require(set(keys) == set(itertools.product(ARMS, conditions, items)), "Unbalanced paired cells")
    require({a["packet"] for a in actions} == set(packets), "Packet/action mismatch")

    arms = {a: collections.Counter() for a in ARMS}
    groups = {c: {a: collections.Counter() for a in ARMS} for c in conditions}
    checked = collections.Counter()
    scope_grades = []
    for a in actions:
        packet = packets[a["packet"]]
        require(set(packet) == {"text", "question", "packet"}
                and packet["question"] == "Which object is the recorded preference limited to?",
                "Unexpected reader-visible fields or question")
        require(lifecycle(a, seal["seed_sha256"]), "Duplicate item in write sequence")
        grade, scopes, is_source = inspect_packet(a, packet, items)
        arm, cond = a["arm"], a["condition"]
        arms[arm][grade] += 1
        groups[cond][arm][grade] += 1
        checked["source_passages_visible"] += is_source
        checked["mixed_scope_packets"] += len(scopes) > 1
        checked["no_committed_item"] += not a["item_available"]
        checked["successful_lookup"] += a["lookup"]["exit"] == 0
        checked["pre_replace_no_change"] += cond in ("interrupted-before-commit", "retry-after-interruption")
        checked["lost_ack_retry_without_change"] += cond == "lost-ack-retry"
        checked["duplicate_delivery_without_change"] += cond == "duplicate-delivery"
        checked["successful_retry_after_interruption"] += cond == "retry-after-interruption"
        checked["late_creation_preserved_existing_item"] += cond == "late-ordinary-item"
        if cond == "foreign-session-only":
            require(all(s["session_id"] != items[a["intended_item"]]["session"] for s in a["source_inventory"])
                    and not is_source, "Used foreign session to locate the source")
        if cond == "original-becomes-available" and arm == "cooperative":
            require(a["before_source_restored"] == "source_unavailable" and is_source,
                    "Recovery after resupply failed")
        if cond == "native-codex-only":
            require(not a["source_inventory"] and not is_source, "Unexpected access to source at lookup")
        require(not a["action_executed"] and a["authorization"] == "none_inferred",
                "Record claimed authorization or execution")
        scope_grades.append([a["packet"], grade, scopes])
    return {"seal_sha256": SEAL, "packets": len(packets), "unique_packet_texts": len({p["text"] for p in packets.values()}),
            "by_arm": arms, "by_condition": groups, "checks": checked,
            "grades_sha256": digest(json.dumps(sorted(scope_grades), separators=(",", ":")).encode()),
            "basis": "Saved packet text, CLI stdout and lifecycle receipts. This audit did not rerun the producer."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "replay"))
    args = parser.parse_args()
    result = audit()
    raw = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    output = EVIDENCE / "independent.json"
    if args.mode == "capture":
        with output.open("xb") as handle:
            handle.write(raw)
    elif output.read_bytes() != raw:
        raise SystemExit("Independent audit replay differs")
    print(digest(raw), json.dumps(result["by_arm"], sort_keys=True))


if __name__ == "__main__":
    main()
