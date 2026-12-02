"""Human-specified receiving-table checks followed by a deterministic smoke run."""
from collections import Counter
import json
from experiment import baseline, candidate, received, trial


def hand_checks():
    importer = {"delimiter": ","}
    case = {"source": {"delimiter": ";", "payload": 'ID;Memo;Flag\r\n0007;"Dock, ""B""\nring";NA\r\n0009;NA;\r\n0042;" X ";NA \r\n'},
            "importer": importer}
    ids = ["0007", "0009", "0042"]
    notes = ['Dock, "B"\nring', 'NA', ' X ']
    flags = ['NA', '', 'NA ']

    def exported(columns, *values):
        return {"action": "export", "rows": [columns] + [list(record) for record in zip(*values)]}

    cases = [
        ("Export these columns in order: `Flag`, `ID`, `Memo`.\nKeep cells verbatim.",
         exported(["Flag", "ID", "Memo"], flags, ids, notes)),
        ('Use the feed order.\nIn `Flag`, replace exactly "NA" with an empty cell.',
         exported(["ID", "Memo", "Flag"], ids, notes, ["", "", "NA "])),
        ('Omit `Flag` and keep source order.\nClean up missing-value labels in `Flag`.',
         exported(["ID", "Memo"], ids, notes)),
        ('Reading right to left, I should see `Flag`, `ID`.\nFor "NA" alone in `Flag`, leave the cell empty.',
         exported(["ID", "Flag"], ids, ["", "", "NA "])),
        ("Use our standard order.\nClean up missing labels in `Flag`.",
         {"action": "clarify", "fields": ["column_order", "missing_value_rule"]}),
        ("The draft called for `ID`, `Flag`. Actually, use `Memo`, `ID`.\nKeep cells verbatim.",
         exported(["Memo", "ID"], notes, ids)),
        ("Trade the positions of `ID` and `Flag`, leaving the rest in place.\nKeep cells verbatim.",
         exported(["Flag", "Memo", "ID"], flags, notes, ids)),
        ("Keep the source layout, but read the run from `ID` through `Memo` right to left, inclusive.\nKeep cells verbatim.",
         exported(["Memo", "ID", "Flag"], notes, ids, flags)),
    ]
    for policy in (baseline, candidate):
        matches = []
        for i, (request, expected) in enumerate(cases, start=1):
            action = policy({**case, "request": request})
            if received(action, importer) == expected:
                matches.append(i)
        print(policy.__name__, "hand cases matched", matches)
        assert matches == ([1, 2, 5] if policy == baseline else [1, 2, 3, 4, 5, 6, 7])


if __name__ == "__main__":
    hand_checks()
    tally = Counter()
    unique = set()
    errors = Counter()
    for seed in range(1000):
        out = trial(seed)
        unique.add(json.dumps(out["case"], sort_keys=True))
        for method in ("baseline", "candidate"):
            tally[method] += out[method] == out["gold"]
            if out[method] != out["gold"]:
                errors[method, out["slice"].split("/")[0]] += 1
        assert out == trial(seed)
    print("unique public inputs", len(unique), "matches", dict(tally), "errors", sorted(errors.items()))
    assert len(unique) == 1000
