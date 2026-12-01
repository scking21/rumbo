"""Assign named work to named people, or ask which assignment was intended."""

import random
import re


PEOPLE = (
    "Ada", "Bea", "Cam", "Dev", "Eli", "Fay", "Gus", "Inez", "Jae",
    "Kit", "Leo", "Min", "Nia", "Omar", "Paz", "Remy", "Sana", "Tess",
)
TITLES = (
    "Badge inventory", "Booth setup", "Bus roster", "Catering invoice",
    "Chair count", "Door schedule", "Equipment log", "Floor plan",
    "Guest list", "Hall booking", "Help desk", "Lighting check",
    "Meal count", "Poster proof", "Room survey", "Sign audit",
    "Stage layout", "Travel claim", "Water order", "Welcome map",
)
FAMILIES = (
    "ordered", "shared", "explicit_crossing", "unequal_lists",
    "pairing_unspecified", "scope_unspecified", "reverse_order",
    "ordinal_reference", "new_order_idiom", "availability_shift",
)


def joined(items, delimiter):
    if delimiter == " and " and len(items) > 2:
        return ", ".join(items[:-1]) + ", and " + items[-1]
    return delimiter.join(items)


def assigned(pairs):
    return {"action": "assign", "pairs": [list(p) for p in sorted(pairs)]}


def clarify(reason):
    return {"action": "clarify", "reason": reason}


def generate(seed):
    """Sample an assignment plan, then render it into a separate public case."""
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    size = rng.choice([2, 3, 4])
    if family in {"ordinal_reference", "availability_shift"}:
        size = 2
    other_size = size
    if family == "shared":
        other_size = rng.choice([2, 3, 4])
    elif family == "unequal_lists":
        other_size = rng.choice([i for i in (2, 3, 4, 5) if i != size])

    people = rng.sample(PEOPLE, size)
    tasks = rng.sample(TITLES, other_size)
    ps = joined(people, rng.choice((" and ", ", ", " / ")))
    ts = joined(tasks, rng.choice((" and ", ", ", " / ")))
    in_order = list(zip(people, tasks))
    backwards = list(zip(reversed(people), tasks))

    if family in {"ordered", "unequal_lists"}:
        message = rng.choice((
            f"Assign {ts} to {ps}, respectively.",
            f"{ps} will take {ts}, in that order.",
            f"Pair the owners ({ps}) with the tickets ({ts}) in the listed order, one apiece.",
        ))
        answer = assigned(in_order) if size == other_size else clarify("unequal_lists")
    elif family == "shared":
        message = rng.choice((
            f"Assign {ts} to {ps}. Every person gets every ticket.",
            f"{ps} will each cover all of these tickets: {ts}.",
            f"Make {ps} joint owners of {ts}.",
        ))
        if size == 2 and rng.choice((True, False)):
            message = f"Both {people[0]} and {people[1]} should own every ticket listed here: {ts}."
        answer = assigned((p, t) for p in people for t in tasks)
    elif family == "explicit_crossing":
        shift = rng.randrange(1, size)
        allocation = list(zip(people, tasks[shift:] + tasks[:shift]))
        lines = []
        for p, t in rng.sample(allocation, size):
            lines.append(rng.choice((f"Give {t} to {p}", f"{p} takes {t}", f"Put {p} on {t}")))
        message = f"The names are {ps}. The tickets are {ts}. " + rng.choice((". ", "; ", " while ", ", then ", " and then ")).join(lines) + "."
        answer = assigned(allocation)
    elif family == "pairing_unspecified":
        message = rng.choice((
            f"Split {ts} among {ps}, one ticket apiece. The two lists were sorted separately.",
            f"{ps} each need one of {ts}. Those names are in no particular order.",
            f"Put one ticket per person on the board. People: {ps}. Tickets: {ts}.",
        ))
        answer = clarify("pairing")
    elif family == "scope_unspecified":
        message = rng.choice((f"Assign {ts} to {ps}.", f"Can {ps} cover {ts}?", f"Put {ps} down for {ts}."))
        if other_size == 2 and rng.choice((True, False)):
            message = f"Hand both {tasks[0]} and {tasks[1]} over to {ps}."
        answer = clarify("distribution")
    elif family == "reverse_order":
        message = rng.choice((
            f"The people are {ps}. Allocate {ts} in reverse owner order.",
            f"Tickets: {ts}. Owners: {ps}. For the pairing read the owners from right to left.",
            f"Keep {ts} in order but take {ps} starting with the last name and working back.",
        ))
        answer = assigned(backwards)
    elif family == "ordinal_reference":
        swap = rng.choice((True, False))
        owner_order = people[::-1] if swap else people
        a, b = ("latter", "former") if swap else ("former", "latter")
        message = (f"The tickets are {ts}. The people are {ps}. "
                   f"The former ticket goes to the {a} person, and the latter ticket goes to the {b} person.")
        answer = assigned(zip(owner_order, tasks))
    elif family == "new_order_idiom":
        reverse = rng.choice((True, False))
        if reverse:
            phrase = rng.choice(("Walk the owners bottom-up and the tickets top-down.",
                                 "Start at opposite ends of the rosters, with the last owner handling the first ticket."))
        else:
            phrase = rng.choice(("Walk both rosters from the top, one line at a time.",
                                 "Read the two columns side by side, matching line for line.",
                                 "Keep a finger on each roster and advance them together."))
        message = f"Owners: {ps}. Tickets: {ts}. {phrase}"
        answer = assigned(backwards if reverse else in_order)
    else:
        # The shift uses availability constraints rather than list syntax.
        morning_person, afternoon_person = rng.sample(people, 2)
        morning_task, afternoon_task = rng.sample(tasks, 2)
        message = (f"Owners: {ps}. Tickets: {ts}. Assign one each, using their availability. "
                   f"{morning_task} ends at noon. {afternoon_task} begins after lunch. "
                   f"{morning_person} leaves at noon. {afternoon_person} only works afternoons.")
        answer = assigned(((morning_person, morning_task), (afternoon_person, afternoon_task)))

    prefix = rng.choice(("", "For this handoff, please use the following. ", "Here is the coverage request. "))
    # Directory order has no bearing on the answer. Some valid entries are unused.
    known_people = people + rng.sample([p for p in PEOPLE if p not in people], rng.randint(1, 3))
    known_tasks = tasks + rng.sample([t for t in TITLES if t not in tasks], rng.randint(1, 3))
    rng.shuffle(known_people)
    rng.shuffle(known_tasks)
    return {"request": prefix + message, "people": known_people, "tickets": known_tasks}, answer, family


def read_mentions(message, catalog):
    """Find whole catalog names in textual order, including repeated mentions."""
    hits = []
    lower = message.lower()
    for name in catalog:
        # The generated catalog contains unique names with no overlapping entries.
        for match in re.finditer(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", lower):
            hits.append((match.start(), name))
    return [name for _, name in sorted(hits)]


def unique(names):
    return list(dict.fromkeys(names))


def local_pairs(message, people, tasks, separator):
    pairs = []
    for clause in re.split(separator, message, flags=re.I):
        ps = unique(read_mentions(clause, people))
        ts = unique(read_mentions(clause, tasks))
        if len(ps) == len(ts) == 1:
            pairs.append((ps[0], ts[0]))
    if (pairs and len(set(pairs)) == len(people) == len(tasks)
            and {p for p, _ in pairs} == set(people)
            and {t for _, t in pairs} == set(tasks)):
        return assigned(set(pairs))
    return None


def baseline(case):
    """Local clause proximity, standard shared cues, then mention-order zip."""
    s = case["request"].lower()
    ps = unique(read_mentions(s, case["people"]))
    ts = unique(read_mentions(s, case["tickets"]))
    explicit = local_pairs(s, ps, ts, r"[.;!?]|\bwhile\b")
    if explicit:
        return explicit
    if re.search(r"\bboth\b|every ticket|joint owners|each cover all", s):
        return assigned((p, t) for p in ps for t in ts)
    if len(ps) != len(ts):
        return clarify("unequal_lists")
    return assigned(zip(ps, ts))


def candidate(case):
    """Resolve supported evidence and ask when the mapping is underdetermined."""
    s = case["request"].lower()
    ps = unique(read_mentions(s, case["people"]))
    ts = unique(read_mentions(s, case["tickets"]))
    explicit = local_pairs(s, ps, ts, r"[.;!?]|(?:,|\band)\s+then\b|\b(?:while|whereas)\b")
    if explicit:
        return explicit
    if re.search(r"every ticket|every person gets every|joint owners|each (?:cover|own) all", s):
        return assigned((p, t) for p in ps for t in ts)
    ordinal = re.search(r"(?:former|first) ticket goes to the (former|latter) person", s)
    if ordinal and len(ps) == len(ts) == 2:
        return assigned(zip(ps if ordinal[1] == "former" else ps[::-1], ts))
    reverse = re.search(r"reverse|right to left|last name|bottom-up|opposite ends", s)
    ordered = re.search(r"respectively|in (?:that|the listed) order|line for line|one line at a time", s)
    if reverse or ordered:
        if len(ps) != len(ts):
            return clarify("unequal_lists")
        return assigned(zip(ps[::-1] if reverse else ps, ts))
    if re.search(r"apiece|one (?:of|each|ticket per person)|each need one", s):
        return clarify("pairing")
    return clarify("distribution")


def trial(seed):
    case, gold, family = generate(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case), "candidate": candidate(case), "slice": family}
