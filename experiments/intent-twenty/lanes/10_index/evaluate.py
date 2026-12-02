"""Check hand-authored answers over changing prefixes and exact generated cases."""

import collections
import json
from experiment import Index, Scan, trial


def handcheck():
    events = [
        ["set", "B", "Lin", "ready", 3, "file proof"],
        ["set", "A", "Lin", "conflict", 3, ["hold invoice", "send invoice"]],
        ["set", "A", "Moe", "ready", 4, "review invoice"],
        ["set", "A", "Moe", "invalid", 4, None],
        ["retract", 1],
        ["retract", 3],
        ["retract", 2],
        ["set", "A", "Lin", "ready", 5, "return case"],
        ["set", "B", "Lin", "done", 3, None],
        ["set", "A", "Lin", "waiting", 8, None],
        ["retract", 8],
        ["retract", 9],
    ]
    idle = {"action": "idle"}
    file_proof = {"action": "work", "task": "B", "step": "file proof"}
    clarify = {"action": "clarify", "task": "A", "options": ["hold invoice", "send invoice"]}
    review = {"action": "work", "task": "A", "step": "review invoice"}
    send_back = {"action": "work", "task": "A", "step": "return case"}
    # One manual answer for each owner after each prefix, including initial state.
    answers = [
        (idle, idle), (file_proof, idle), (clarify, idle), (file_proof, review),
        (file_proof, idle), (file_proof, idle), (file_proof, review),
        (file_proof, idle), (send_back, idle), (send_back, idle), (idle, idle),
        (file_proof, idle), (send_back, idle),
    ]
    methods = [Scan([]), Index([])]
    for i, expected in enumerate(answers):
        for method in methods:
            if i:
                method.update(events[i-1:i])
            for owner, gold in zip(("Lin", "Moe"), expected):
                assert method.query(owner) == gold, (i, method, owner)
    return len(answers) * 2


def evaluate(start, size):
    counts = collections.Counter()
    actions = collections.Counter()
    cases = set()
    largest = 0
    for seed in range(start, start + size):
        row = trial(seed)
        assert row["baseline"] == row["gold"], seed
        assert row["candidate"] == row["gold"], seed
        public = json.dumps(row["case"], separators=(",", ":"), sort_keys=True)
        cases.add(public)
        largest = max(largest, len(public.encode()))
        counts[row["slice"]] += 1
        actions[row["gold"]["action"]] += 1
    print(start, size, len(cases), largest, dict(sorted(counts.items())), dict(actions))


if __name__ == "__main__":
    print("hand checks per method", handcheck())
    evaluate(0, 2048)
    evaluate(90000, 2048)
