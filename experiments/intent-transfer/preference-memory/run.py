"""Replay sealed synthetic histories. Python 3.9+ standard library."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASK = "ASK"
POLICIES = ("latest_value", "scoped_chronological", "scoped_precedence")


def matches(scope, context):
    return all(context.get(key) == value for key, value in scope.items())


def active_instructions(events, date, context):
    instructions = []
    for index, event in enumerate(events):
        frame = event["frame"]
        if frame["kind"] == "withdraw":
            target = frame["target"]
            instructions = [(i, row) for i, row in instructions
                            if target != "all" and row.get("scope", {}) != target]
        elif frame["kind"] == "set":
            if frame.get("replace") == "all":
                instructions.clear()
            instructions.append((index, frame))

    eligible = []
    for index, frame in instructions:
        scope = frame.get("scope", {})
        if not matches(scope, context):
            continue
        if date < frame.get("starts", date) or date > frame.get("through", date):
            continue
        receipts = [e["frame"] for e in events[index + 1:]
                    if e["frame"]["kind"] == "receipt" and matches(scope, e["frame"])]
        if "ship_quota" in frame:
            shipments = {r["item"] for r in receipts if r["status"] == "shipped"}
            if len(shipments) >= frame["ship_quota"]:
                continue
        if any(r["status"] == frame.get("until_status") for r in receipts):
            continue
        eligible.append(frame)
    return eligible


def predict(events, probe):
    """Only prefix, probe date and context reach the scored resolver."""
    current = next((e["frame"]["value"] for e in reversed(events)
                    if e["frame"]["kind"] in ("pick", "set")), ASK)
    eligible = active_instructions(events, probe["date"], probe["context"])
    latest = eligible[-1]["value"] if eligible else ASK
    by_scope = {frozenset(frame.get("scope", {}).items()): frame["value"]
                for frame in eligible}
    survivors = {value for scope, value in by_scope.items()
                 if not any(scope < other for other in by_scope)}
    resolved = next(iter(survivors)) if len(survivors) == 1 else ASK
    return dict(zip(POLICIES, (current, latest, resolved)))


def load_records(name):
    return [json.loads(line) for line in (ROOT / name).read_text().splitlines()]


def verify_frozen():
    for line in (ROOT / "FROZEN.sha256").read_text().splitlines():
        expected, filename = line.split()
        if hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen file has changed: {filename}")


def replay(histories):
    predictions = {}
    for history in histories:
        dates = [event["date"] for event in history["events"]]
        if dates != sorted(dates):
            raise ValueError(f"Event sequence is disordered: {history['id']}")
        rows = []
        for probe in history["probes"]:
            # Within a date the input does not order probes against events.
            # Every probe uses an event-free date in this corpus.
            if probe["date"] in dates:
                raise ValueError("A same-date event needs an explicit time.")
            prefix = [e for e in history["events"] if e["date"] < probe["date"]]
            answers = predict(prefix, probe)
            assert all(v in [ASK, *probe["options"]] for v in answers.values())
            rows.append({"date": probe["date"], "prefix_events": len(prefix),
                         "predictions": answers})
        predictions[history["id"]] = rows
    return predictions


def score(predictions, truth):
    totals = {policy: Counter() for policy in POLICIES}
    families = defaultdict(Counter)
    pairs = defaultdict(lambda: {name: True for name in POLICIES})
    transcripts = []
    comparison = Counter()
    for history in truth:
        identifier = history["id"]
        previous = None
        history_ok = {name: True for name in POLICIES}
        assert len(predictions[identifier]) == len(history["gold"]) == 3
        for idx, (row, label) in enumerate(zip(predictions[identifier], history["gold"])):
            base = {"id": identifier, "family": history["family"], "pair": history["pair"],
                    "probe": idx + 1, "expected": label["answer"], **row}
            transcripts.append(base)
            wanted = label["answer"]
            families[history["family"]]["probes"] += 1
            answers = row["predictions"]
            comparison["both_correct" if answers[POLICIES[1]] == answers[POLICIES[2]] == wanted
                       else "candidate_only" if answers[POLICIES[2]] == wanted
                       else "baseline_only" if answers[POLICIES[1]] == wanted
                       else "neither_correct"] += 1
            for name, answer in answers.items():
                counts = totals[name]
                correct = wanted == answer
                counts["probes"] += 1
                counts["correct"] += correct
                counts["answerable"] += wanted != ASK
                counts["unsettled"] += wanted == ASK
                counts["concrete_on_unsettled"] += wanted == ASK and answer != ASK
                counts["unnecessary_ask"] += wanted != ASK and answer == ASK
                counts["wrong_value_on_answerable"] += wanted != ASK and answer not in (wanted, ASK)
                families[history["family"]][name] += correct
                history_ok[name] &= correct
                pairs[history["pair"]][name] &= correct
                if previous is not None and wanted != ASK and previous["expected"] not in (ASK, wanted):
                    counts["changed_value_transitions"] += 1
                    counts["changed_value_transitions_correct"] += correct and previous["predictions"][name] == previous["expected"]
                if "transition" in label:
                    assert previous is not None and previous["expected"] not in (ASK, wanted)
                    key = label["transition"]
                    counts[key] += 1
                    counts[key + "_correct"] += correct and previous["predictions"][name] == previous["expected"]
            previous = base
        for name, ok in history_ok.items():
            totals[name]["histories"] += 1
            totals[name]["histories_exact"] += ok
    for pair in pairs.values():
        for name, ok in pair.items():
            totals[name]["pairs"] += 1
            totals[name]["pairs_exact"] += ok
    return transcripts, {"policy": totals, "correct_by_family": dict(families),
                         "candidate_vs_scoped": comparison}


def serialize(value):
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate retained outputs")
    args = parser.parse_args()
    verify_frozen()
    histories = load_records("histories.jsonl")
    predictions = replay(histories)  # The resolver never receives the scoring key.
    truth = load_records("gold.jsonl")
    if len(truth) != len(histories) or len(set(x["id"] for x in truth)) != len(truth):
        raise ValueError("Truth must contain one row per history.")
    transcript, result = score(predictions, truth)
    outputs = {"results.jsonl": "".join(json.dumps(row, sort_keys=True) + "\n" for row in transcript),
               "summary.json": serialize(result)}
    for path, data in outputs.items():
        path = ROOT / path
        if args.write:
            path.write_text(data)
        elif path.read_text() != data:
            raise ValueError(f"Retained result differs: {path.name}")
    print(serialize(result["policy"]), end="")


if __name__ == "__main__":
    main()
