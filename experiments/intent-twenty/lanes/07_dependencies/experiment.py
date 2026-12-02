"""Immediate activity selection under completion prerequisites."""
import itertools
import random
import re


CATALOGS = (
    ("Inspect the hall", "Confirm the venue", "Book the pianist", "Prepare badges",
     "Print the agenda", "Approve the menu", "Release tickets", "Check the exits",
     "Brief the stewards", "Schedule the rehearsal", "Publish the seating chart", "Collect the keys"),
    ("Verify the proof", "Review the index", "Copyedit the captions", "Clear the rights",
     "Check the footnotes", "Sign the contract", "Export the cover", "Confirm the byline",
     "Set the print run", "Order the paper", "Deliver the manuscript", "Send the galley"),
    ("Check the inventory", "Approve the packing list", "Seal the cartons", "Book the courier",
     "Confirm the address", "Assign a dock", "Print the labels", "Issue the receipt",
     "Scan the pallet", "Record the weight", "Reserve the lift", "Open the loading bay"),
    ("Inspect the gallery", "Install the lights", "Hang the panels", "Approve the labels",
     "Catalog the objects", "Record the loan", "Check the mounts", "Unpack the frames",
     "Issue the invitations", "Schedule the tour", "Prepare the wall text", "Test the projector"),
)
FAMILIES = ("all_required", "one_suffices", "unconfirmed", "canceled_gate",
            "canceled_target", "reopened_target", "revised_completion", "same_batch_chain",
            "independent_work", "both_plus_choice", "alternative_pair", "standard_quorum",
            "postposed_quorum")
STATES = ("queued", "queued", "complete", "complete", "canceled", "unknown", "in progress")
RULES = ("Select the requested activities we can start now. Work defaults to queued. "
         "Only queued activities can start. A prerequisite needs confirmed completion. "
         "The greatest update number for each activity is current. Starting work does not complete it.")
NAME = re.compile(r'"([^"]+)"')
TOKEN = re.compile(r'"([^"]+)"|(\()|(\))|\b(and|or)\b|([^\s]+)')


def _make_gate(kind, names, rng):
    """Construct minimal sufficient sets and render the corresponding user wording."""
    q = [f'"{name}"' for name in names]
    if kind == "free":
        return [()], ""
    if len(names) == 1:
        return [tuple(names)], q[0]
    if kind == "all":
        prefix = rng.choice(("both ", "all of ", "")) if len(names) == 2 else rng.choice(("", "all of "))
        return [tuple(names)], prefix + " and ".join(q)
    if kind == "any":
        return [(n,) for n in names], rng.choice(("either ", "one of ", "")) + " or ".join(q)
    if kind == "mixed_and":
        return [(names[0], n) for n in names[1:]], q[0] + " and (" + " or ".join(q[1:]) + ")"
    if kind == "mixed_or":
        return [(names[0],), tuple(names[1:])], "(" + " and ".join(q[1:]) + ") or " + q[0]
    needed = rng.randint(2, len(names) - 1)
    count = {2: "two", 3: "three"}[needed]
    listed = ", ".join(q[:-1]) + " and " + q[-1]
    if kind == "quorum":
        text = "at least " + count + " of " + listed
    else:
        text = listed + rng.choice((". For this list, ", ". From that group, ")) + count + " completions suffice"
    return list(itertools.combinations(names, needed)), text


def _line(target, expression, rng):
    title = f'"{target}"'
    if not expression:
        return rng.choice((f"Start {title} independently.", f"{title} can start without prerequisites."))
    if ". " not in expression and rng.randrange(3) == 0:
        return f"On completion of {expression}, start {title}."
    return rng.choice((f"Start {title} after {expression}.", f"{title} can start after {expression}."))


def _make_case(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    names = rng.sample(rng.choice(CATALOGS), 10)
    main, adjacent, independent, optional = names[:4]
    deps = names[4:]
    rng.shuffle(deps)
    needed = rng.randint(3, 4)
    kind = {
        "one_suffices": "any", "both_plus_choice": "mixed_and", "alternative_pair": "mixed_or",
        "standard_quorum": "quorum", "postposed_quorum": "postfix",
    }.get(family, "all")
    main_deps = deps[:needed] if kind != "all" else deps[:rng.randint(1, 3)]
    states = {name: rng.choice(STATES + (None,)) for name in names}
    history = {}
    states[main] = "queued"
    if family in {"unconfirmed", "canceled_gate", "revised_completion", "independent_work"}:
        states.update(dict.fromkeys(main_deps, "complete"))
        states[main_deps[0]] = {
            "unconfirmed": rng.choice((None, "unknown")), "canceled_gate": "canceled",
            "revised_completion": rng.choice(("queued", "unknown", "canceled")),
            "independent_work": "in progress",
        }[family]
        if family == "revised_completion":
            history[main_deps[0]] = ["complete"]
    elif family in {"reopened_target", "canceled_target"}:
        states.update(dict.fromkeys(main_deps, "complete"))
        states[main] = "queued" if family == "reopened_target" else "canceled"
        history[main] = ["canceled" if family == "reopened_target" else "queued"]
    elif family == "same_batch_chain":
        main_deps = [adjacent]
        states[adjacent] = "queued"
    elif kind in {"quorum", "postfix", "mixed_or", "mixed_and", "all", "any"}:
        states.update({n: rng.choice(("complete", "queued", "complete", "unknown")) for n in main_deps})
    adjacent_kind = "free" if family == "same_batch_chain" else rng.choice(("all", "any", "free"))
    if family == "independent_work":
        states[independent] = "queued"
    specs = [(main, kind, main_deps), (adjacent, adjacent_kind, rng.sample(deps, rng.randint(1, 3))),
             (independent, "free", []),
             (optional, rng.choice(("free", "all", "any")), rng.sample([main, adjacent] + deps, rng.randint(1, 3)))]
    rules, requests = {}, []
    for target, form, inputs in specs:
        sufficient, expression = _make_gate(form, inputs, rng)
        rules[target] = sufficient
        requests.append(_line(target, expression, rng))
    rng.shuffle(requests)

    # The current snapshot is fixed before any numbered updates or distractors are generated.
    trails = []
    for name, status in states.items():
        if status is None:
            continue
        prior = history.get(name, [rng.choice(STATES) for _ in range(rng.randrange(3))])
        trails.append((name, prior + [status]))
    updates = []
    number = rng.randrange(10)
    while trails:
        i = rng.randrange(len(trails))
        name, trail = trails[i]
        number += rng.randint(1, 4)
        updates.append([number, name, trail.pop(0)])
        if not trail:
            trails.pop(i)
    rng.shuffle(updates)
    public = {"instructions": RULES, "requests": requests, "updates": updates}
    completed = {name for name, state in states.items() if state == "complete"}
    gold = sorted(target for target, alternatives in rules.items()
                  if states[target] in (None, "queued") and
                  any(completed.issuperset(group) for group in alternatives))
    return public, gold, family


def _read_line(line):
    text = line.removesuffix(".")
    if text.startswith("On completion of "):
        expr, title = text[len("On completion of "):].rsplit(", start ", 1)
        return NAME.fullmatch(title)[1], expr
    title = NAME.search(text)
    tail = text[title.end():].strip()
    for lead in ("after ", "can start after "):
        if tail.startswith(lead):
            return title[1], tail[len(lead):]
    return title[1], "" if tail in {"independently", "can start without prerequisites"} else None


def _flat(expr, complete):
    names = NAME.findall(expr)
    wording = NAME.sub("", expr)
    for count, word in ((2, "two"), (3, "three")):
        if re.search(rf"at least {word} of|{word} completions suffice", wording):
            return sum(n in complete for n in names) >= count
    if re.search(r"\bor\b|\bone of\b|\beither\b", wording):
        return any(n in complete for n in names)
    return bool(names) and all(n in complete for n in names)


def _composed(expr, complete):
    match = re.fullmatch(r"at least (two|three) of (.+)", expr)
    if match:
        count = {"two": 2, "three": 3}[match[1]]
        return sum(n in complete for n in NAME.findall(match[2])) >= count
    expr = re.sub(r"^(?:both |either |all of |one of )", "", expr)
    tokens = []
    for quoted, left, right, op, unknown in TOKEN.findall(expr):
        if unknown:
            return False
        tokens.append((quoted in complete) if quoted else left or right or op)
    position = 0

    def parse(min_priority):
        nonlocal position
        if position >= len(tokens):
            raise ValueError
        value = tokens[position]
        position += 1
        if value == "(":
            value = parse(1)
            if position >= len(tokens) or tokens[position] != ")":
                raise ValueError
            position += 1
        elif not isinstance(value, bool):
            raise ValueError
        while position < len(tokens):
            operator = tokens[position]
            priority = {"and": 2, "or": 1}.get(operator, 0)
            if priority < min_priority:
                break
            position += 1
            right = parse(priority + 1)
            value = (value and right) if operator == "and" else (value or right)
        return value

    try:
        result = parse(1)
    except ValueError:
        return False
    return position == len(tokens) and result


def _predict(case, gate_reader):
    latest = {}
    for number, name, status in case["updates"]:
        if name not in latest or latest[name][0] < number:
            latest[name] = (number, status)
    completed = {name for name, (_, status) in latest.items() if status == "complete"}
    eligible = []
    for line in case["requests"]:
        name, expr = _read_line(line)
        if latest.get(name, (0, "queued"))[1] != "queued" or expr is None:
            continue
        if not expr or gate_reader(expr, completed):
            eligible.append(name)
    return sorted(eligible)


def baseline(case):
    return _predict(case, _flat)


def candidate(case):
    return _predict(case, _composed)


def trial(seed):
    case, gold, family = _make_case(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case), "candidate": candidate(case), "slice": family}
