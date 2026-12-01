"""Hand-written cases independent of the case renderer and oracle."""
from experiment import baseline, candidate


def check():
    # Every expression uses the same three prerequisite names. No generator calls.
    rows = [
        ('Start "Pack" after both "Label" and "Seal".', {"Seal"}, False),
        ('Start "Pack" after both "Label" and "Seal".', {"Label", "Seal"}, True),
        ('On completion of either "Label" or "Seal", start "Pack".', {"Seal"}, True),
        ('Start "Pack" after "Label" and ("Inspect" or "Seal").', {"Inspect"}, False),
        ('Start "Pack" after "Label" and ("Inspect" or "Seal").', {"Label", "Inspect"}, True),
        ('"Pack" can start after ("Label" and "Inspect") or "Seal".', {"Label"}, False),
        ('"Pack" can start after ("Label" and "Inspect") or "Seal".', {"Seal"}, True),
        ('Start "Pack" after at least two of "Label", "Inspect" and "Seal".', {"Inspect", "Seal"}, True),
        ('Start "Pack" after "Label", "Inspect" and "Seal". For this list, two completions suffice.',
         {"Inspect", "Seal"}, True),
    ]
    fixtures = [({"requests": [line, 'Start "File" independently.'],
                  "updates": [[i + 1, name, "complete"] for i, name in enumerate(sorted(done))]},
                 ["File", "Pack"] if permit else ["File"]) for line, done, permit in rows]
    chained = ['Start "Pack" after "Seal".', 'Start "Seal" independently.', 'Start "File" independently.']
    fixtures.extend([
        ({"requests": chained, "updates": []}, ["File", "Seal"]),
        ({"requests": chained, "updates": [[9, "Seal", "canceled"], [4, "Seal", "complete"]]}, ["File"]),
        ({"requests": chained, "updates": [[4, "Seal", "canceled"], [9, "Seal", "queued"]]}, ["File", "Seal"]),
        ({"requests": chained, "updates": [[9, "Pack", "in progress"], [5, "Seal", "complete"]]}, ["File"]),
        ({"requests": chained, "updates": [[3, "File", "unknown"], [2, "Seal", "unknown"]]}, []),
    ])
    for method in (baseline, candidate):
        missed = [index + 1 for index, (case, answer) in enumerate(fixtures) if method(case) != answer]
        print(method.__name__, len(fixtures) - len(missed), "of", len(fixtures), "; missed", missed)
        assert missed == ([4, 6] if method is baseline else [9])


if __name__ == "__main__":
    check()
