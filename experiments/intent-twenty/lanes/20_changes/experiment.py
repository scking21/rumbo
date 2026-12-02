"""Compare successive lists or keyed tables under the reader's requested scope."""

import random
import re
from collections import Counter
from itertools import zip_longest


CATALOGS = {
    "reading list": ("Anemone", "Blue dusk", "Cold morning", "Drift", "Ember", "Fallow", "Glint", "Harbor", "Ink", "Juniper", "Keel", "Lichen"),
    "dispatch manifest": ("Adapter", "Batteries", "Cable", "Dock", "Envelope", "Filter", "Gloves", "Hub", "Insert", "Journal", "Kit", "Lamp"),
    "session roster": ("Alex", "Blair", "Cam", "Dani", "Eden", "Fern", "Gray", "Harper", "Ira", "Jules", "Kai", "Lee"),
}

# Wording is authored against a private request brief. The readers are separate.
DIRECT = {
    "membership": ("Which distinct labels appeared or disappeared?", "Give me membership changes by label."),
    "frequency": ("Compare copy counts for each label.", "Report the net quantity change for each label."),
    "slots": ("Which numbered positions carry a different label now?", "Compare labels slot by slot."),
    "keys": ("Track records by stable ID and include changes to their labels.", "Match by row ID and give me all edits."),
}
CONTEXTUAL = {
    "membership": ("Ignore the arrangement and repeated copies. Which labels crossed from absent to present or back?",
                   "A label's first arrival or final departure is all I care about."),
    "frequency": ("Order doesn't matter. If three copies became two, the report needs to say so.",
                  "Pool the copies under each label and tell me how many we gained or lost."),
    "slots": ("The numbering stays fixed. Show the old and new label wherever the occupant changed.",
              "Compare line one with line one, line two with line two, and so on."),
    "keys": ("A relabelled entry is still the same record. Follow its identifier across both exports.",
             "Join the exports on their permanent identifiers, even where the display text changed."),
}
FIELD = {
    "membership": ("I need the newcomers and the labels that have vanished altogether.",
                   "Treat the labels like a guest list with one tick per name. Who came aboard or dropped off?"),
    "frequency": ("Treat each appearance as one unit of stock. Give me the net movement per label.",
                  "Think of the two snapshots as tallies on a chalkboard. Which totals would I have to rub out and by how much?"),
    "slots": ("Read the sheets side by side, line for line. Where must I overwrite a label?",
              "Imagine each line is a seat. Which seats have a different name on the card?"),
    "keys": ("An entry keeps its badge through a name change. Reconcile on the badge.",
             "The serial on each entry outlives the writing beside it. What changed for each one?"),
}
MUTATIONS = ("reorder_only", "extra_copy", "lost_copy", "single_rename", "exchange", "mixed", "unchanged", "empty_side")
INTRO = ("What's changed in the {artifact}? ", "Compare the two revisions of this {artifact}. ", "I need the changes in this {artifact}. ")


def generate(seed):
    rng = random.Random(seed)
    artifact = rng.choice(sorted(CATALOGS))
    labels = rng.sample(CATALOGS[artifact], 9)
    n = rng.randint(3, 8)
    codes = ["R" + str(v) for v in rng.sample(range(10, 999), n + 5)]
    before = [(codes[i], rng.choice(labels[:5])) for i in range(n)]
    # Always keep a distinct pair so a pure reorder has an observable label effect.
    before[0] = codes[0], labels[0]
    before[1] = codes[1], labels[1]
    mutation = rng.choice(MUTATIONS)
    after = before.copy()
    if mutation == "reorder_only":
        after[0], after[1] = after[1], after[0]
    elif mutation == "extra_copy":
        after.insert(rng.randrange(n + 1), (codes[n], rng.choice(before)[1]))
    elif mutation == "lost_copy":
        index = rng.randrange(1, n)
        before[index] = codes[index], before[0][1]
        after = before[:index] + before[index + 1:]
    elif mutation == "single_rename":
        index = rng.randrange(n)
        after[index] = codes[index], labels[5]
    elif mutation == "exchange":
        # Same visible labels, different persistent record.
        index = rng.randrange(n)
        after[index] = codes[n], after[index][1]
    elif mutation == "mixed":
        after.pop(rng.randrange(n))
        index = rng.randrange(n - 1)
        after[index] = after[index][0], labels[6]
        after.insert(rng.randrange(n), (codes[n], rng.choice(labels)))
        rng.shuffle(after)
    elif mutation == "empty_side":
        if rng.randrange(2):
            before = []
        else:
            after = []

    table = rng.choice((False, True))
    scope = rng.choice(("membership", "frequency", "slots", "keys") if table else ("membership", "frequency", "slots"))
    wording = rng.choices(("direct", "contextual", "field", "correction"), weights=(4, 3, 2, 2))[0]
    if wording == "correction":
        other = rng.choice([key for key in DIRECT if key != scope and (table or key != "keys")])
        request = "The prior brief said '" + rng.choice(DIRECT[other]) + "' This time, " + rng.choice(CONTEXTUAL[scope])
    else:
        vocabulary = {"direct": DIRECT, "contextual": CONTEXTUAL, "field": FIELD}[wording]
        request = rng.choice(vocabulary[scope])
    case = {
        "request": rng.choice(INTRO).format(artifact=artifact) + request,
        "format": "keyed table" if table else "list",
        "before": [{"id": k, "label": v} for k, v in before] if table else [v for _, v in before],
        "after": [{"id": k, "label": v} for k, v in after] if table else [v for _, v in after],
    }
    family = "field_wording" if wording == "field" else mutation
    return case, scope, family


def reference(case, scope):
    """Quadratic scan of displayed labels or matching IDs, guided by the brief."""
    left, right = case["before"], case["after"]
    changes = []
    if scope == "keys":
        for row in left:
            matches = [item for item in right if item["id"] == row["id"]]
            if not matches or matches[0]["label"] != row["label"]:
                changes.append(["row", row["id"], row["label"], matches[0]["label"] if matches else None])
        for row in right:
            if all(item["id"] != row["id"] for item in left):
                changes.append(["row", row["id"], None, row["label"]])
        return sorted(changes, key=lambda edit: edit[1])
    if case["format"] == "keyed table":
        left = [row["label"] for row in left]
        right = [row["label"] for row in right]
    if scope == "slots":
        for i in range(max(len(left), len(right))):
            old = left[i] if i < len(left) else None
            new = right[i] if i < len(right) else None
            if old != new:
                changes.append(["slot", i + 1, old, new])
    else:
        for label in sorted(set(left + right)):
            old, new = left.count(label), right.count(label)
            if scope == "membership":
                old, new = bool(old), bool(new)
            if old != new:
                changes.append(["label", label, new - old])
    return changes


def render_diff(case, scope):
    before, after = case["before"], case["after"]
    if scope == "keys":
        old = {r["id"]: r["label"] for r in before}
        new = {r["id"]: r["label"] for r in after}
        return [["row", k, old.get(k), new.get(k)] for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]
    if case["format"] == "keyed table":
        before, after = ([r["label"] for r in rows] for rows in (before, after))
    if scope == "slots":
        return [["slot", i, a, b] for i, (a, b) in enumerate(zip_longest(before, after), 1) if a != b]
    if scope == "membership":
        before, after = set(before), set(after)
    delta = Counter(after)
    delta.subtract(before)
    return [["label", name, delta[name]] for name in sorted(delta) if delta[name]]


EXPLICIT = (
    ("membership", r"distinct labels|membership"),
    ("frequency", r"copy counts|net quantity"),
    ("slots", r"numbered positions|slot by slot"),
    ("keys", r"stable id|row id"),
)
SCOPED = (
    ("membership", r"absent to present|first arrival|vanished altogether"),
    ("frequency", r"three copies became two|how many we gained|unit of stock"),
    ("slots", r"occupant changed|line one with line one|line for line"),
    ("keys", r"follow its identifier|permanent identifiers|badge"),
)


def read_scope(case, patterns):
    current_request = case["request"].lower().rsplit("this time,", 1)[-1]
    for scope, expression in patterns:
        if re.search(expression, current_request) and (scope != "keys" or case["format"] == "keyed table"):
            return scope
    return "keys" if case["format"] == "keyed table" else "frequency"


def baseline(case):
    return render_diff(case, read_scope(case, EXPLICIT))


def candidate(case):
    return render_diff(case, read_scope(case, EXPLICIT + SCOPED))


def trial(seed):
    case, scope, family = generate(seed)
    return {"case": case, "gold": reference(case, scope), "baseline": baseline(case), "candidate": candidate(case), "slice": family}
