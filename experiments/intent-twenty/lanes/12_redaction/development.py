"""Reproduce the matched smoke run and an independently labeled transfer packet."""
from collections import Counter, defaultdict
from copy import deepcopy
import json

from experiment import baseline, candidate, trial


# Fresh labels and full hand-authored evidence, with alternate key names in every section.
SOURCE = {
    "edition": "zulbop", "note": "old phone label", "sections": [
        {"heading": "Guest roster", "rows": [
            {"ref": "vexbop", "mark": "plain", "phone": "tone vov", "mail slot": "slot zor",
             "note": "switchboard proof"},
        ]},
        {"heading": "Conveners", "rows": [
            {"ref": "fexfex", "mark": "starred", "dial line": "tone luq", "mailbox": "slot ril"},
            {"ref": "pimlen", "mark": "plain", "extension": "tone rov", "mail slot": "slot zug"},
        ]},
        {"heading": "Office contacts", "rows": [
            {"ref": "zutxel", "mark": "starred", "switchboard": "tone zop", "mailbox": "slot bef",
             "note": "mail slot assembly"},
        ]},
    ],
}
GP, GM = (0, 0, "phone"), (0, 0, "mail slot")
HP, HM = (1, 0, "dial line"), (1, 0, "mailbox")
JP, JM = (1, 1, "extension"), (1, 1, "mail slot")
OP, OM = (2, 0, "switchboard"), (2, 0, "mailbox")

HAND = (
    ("Keep office extensions. Omit telephone fields for all sections.", (GP, HP, JP)),
    ("Keep the organization switchboard and all notes. Drop attendee telephone fields.", (GP,)),
    ("From the participant directory, drop dial lines. Withhold mail slots from facilitators.", (GP, HM, JM)),
    ("Strip mailboxes everywhere except marked hosts.", (GM, JM, OM)),
    ("Make an unchanged copy, including the old phone label.", ()),
    ("Omit extensions only for those running the event.", (HP, JP)),
    ("Elimina los teléfonos de todos excepto los anfitriones.", (GP, OP)),
    ("Haz una copia sin cambios.", ()),
    ("Remove extensions from that list.", None),
    ("For guests, their dial lines should be absent from the copy.", (GP,)),
    ("Leave out mail slots in every section. Preserve office mailboxes.", (GM, HM, JM)),
    ("Withhold mail slots for every section.", (GM, HM, JM, OM)),
)


def hand_gold(deletions):
    if deletions is None:
        return {"action": "clarify", "missing": "section"}
    doc = deepcopy(SOURCE)
    for section, row, key in deletions:
        del doc["sections"][section]["rows"][row][key]
    return {"action": "share_copy", "document": doc}


def main():
    totals = defaultdict(Counter)
    public = set()
    largest = 0
    changed_gold = 0
    for seed in range(1600):
        row = trial(seed)
        assert set(row) == {"case", "gold", "baseline", "candidate", "slice"}
        case = row["case"]
        original = deepcopy(case)
        for method in (baseline, candidate):
            assert row[method.__name__] == method(case)
        assert case == original
        if seed < 20:
            assert row == trial(seed)
        if seed % 2:
            assert previous["case"]["document"] == case["document"]
            assert previous["case"]["request"] != case["request"]
            assert previous["slice"] == row["slice"]
            changed_gold += previous["gold"] != row["gold"]
        else:
            previous = row
        public.add(json.dumps(case, sort_keys=True))
        largest = max(largest, len(json.dumps(row, ensure_ascii=False).encode()))
        counts = totals[row["slice"]]
        counts["n"] += 1
        for name in ("baseline", "candidate"):
            counts[name] += row[name] == row["gold"]
    for label, counts in sorted(totals.items()):
        print(label, counts["n"], counts["baseline"], counts["candidate"])
    print("total", sum((c for c in totals.values()), Counter()))
    print("distinct public, max JSON bytes, changed gold pairs", len(public), largest, changed_gold)
    for method in (baseline, candidate):
        misses = []
        for index, (request, omitted) in enumerate(HAND, 1):
            case = {"request": request, "document": SOURCE}
            if method(case) != hand_gold(omitted):
                misses.append(index)
        print(method.__name__, "hand exact", len(HAND) - len(misses), "/", len(HAND), "misses", misses)


if __name__ == "__main__":
    main()
