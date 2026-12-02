"""Hand-scored scope contrasts, independent diff checks, and deterministic smoke run."""

from collections import Counter, defaultdict
import json

from experiment import baseline, candidate, generate, reference, render_diff, trial


def hand_checks():
    old = [{"id": "A", "label": "Oak"}, {"id": "B", "label": "Elm"}, {"id": "C", "label": "Elm"}]
    new = [{"id": "B", "label": "Elm"}, {"id": "A", "label": "Ash"}, {"id": "D", "label": "Elm"}]
    key_edits = [["row", "A", "Oak", "Ash"], ["row", "C", "Elm", None], ["row", "D", None, "Elm"]]
    label_edits = [["label", "Ash", 1], ["label", "Oak", -1]]
    slot_edits = [["slot", 1, "Oak", "Elm"], ["slot", 2, "Elm", "Ash"]]
    probes = [
        (old, new, "Track these by stable ID.", key_edits),
        (old, new, "I only need membership.", label_edits),
        (old, new, "Compare slot by slot, using labels.", slot_edits),
        (old, new, "Show the net quantity by label.", label_edits),
        (old, new, "Report copy counts. This time, compare line for line.", slot_edits),
        (["A", "B"], ["B", "A"], "Only report membership changes.", []),
        (["A", "B"], ["B", "A"], "Flag each point where the occupant changed.", [["slot", 1, "A", "B"], ["slot", 2, "B", "A"]]),
        (["A"], ["A"] * 3, "When was a label's first arrival or final departure?", []),
        (["A"], ["A"] * 3, "Sum copy counts across slots.", [["label", "A", 2]]),
        (["A"], [], "Compare the labels slot by slot.", [["slot", 1, "A", None]]),
        (["A"], ["A", "A"], "Just the labels that gained their first tick or lost their last.", []),
        ([{"id": "A", "label": "Elm"}], [{"id": "B", "label": "Elm"}], "Reconcile on the badge.",
         [["row", "A", "Elm", None], ["row", "B", None, "Elm"]]),
    ]
    scores = Counter()
    for i, (old, new, request, expected) in enumerate(probes, 1):
        case = {"format": "keyed table" if isinstance(old[0], dict) else "list", "request": request, "before": old, "after": new}
        for policy in (baseline, candidate):
            if policy(case) == expected:
                scores[policy.__name__] += 1
            else:
                print("hand miss", policy.__name__, i)
    print("hand totals", len(probes), dict(scores))
    assert scores["candidate"] == 11


def smoke():
    counts = defaultdict(Counter)
    unique = set()
    crosschecks = 0
    for seed in range(8800, 10848):
        row = trial(seed)
        assert set(row) == {"case", "gold", "baseline", "candidate", "slice"}
        assert row == trial(seed)
        unique.add(json.dumps(row["case"], sort_keys=True))
        for family in ("all", row["slice"]):
            counts[family]["n"] += 1
            for policy in ("baseline", "candidate"):
                counts[family][policy] += row[policy] == row["gold"]
        case, _, _ = generate(seed)
        for scope in ("membership", "frequency", "slots", "keys"):
            if scope == "keys" and case["format"] == "list":
                continue
            assert render_diff(case, scope) == reference(case, scope)
            crosschecks += 1
    print("distinct public cases", len(unique), "scope crosschecks", crosschecks)
    for key in sorted(counts):
        print(key, dict(counts[key]))


if __name__ == "__main__":
    hand_checks()
    smoke()
