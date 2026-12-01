"""An offline, exact-document experiment on making a bounded edited copy."""

import random
import re


# Public-document vocabulary, organized by its planted meaning for generation.
HEADINGS = {
    "guest": ("Attendees", "Guest roster", "Participant directory"),
    "host": ("Hosts", "Facilitator roster", "Conveners"),
    "office": ("Organization", "Office contacts", "Front desk"),
}
KINDS = ("phone", "mail")
FIELDS = {
    "guest": (("phone", "dial line", "extension"), ("mailbox", "mail slot")),
    "host": (("phone", "dial line", "extension"), ("mailbox", "mail slot")),
    "office": (("phone", "switchboard", "extension"), ("mailbox", "mail slot")),
}
ROLES = frozenset(HEADINGS)
TOKEN_PARTS = ("zul", "vop", "ziv", "nel", "fex", "pim", "roq", "lun", "bex", "tel")


def token(rng):
    return rng.choice(TOKEN_PARTS) + rng.choice(TOKEN_PARTS)


def source_packet(rng):
    """Record coordinates at authoring time, independently of surface labels."""
    headings = list(HEADINGS)
    rng.shuffle(headings)
    sections = []
    index = []
    for role in headings:
        section = {"heading": rng.choice(HEADINGS[role]), "rows": []}
        sections.append(section)
        size = rng.randint(1, 2) if role != "office" else 1
        first_star = rng.choice((True, False))
        for row_no in range(size):
            mark = "starred" if first_star != bool(row_no) else "plain"
            note = rng.choice(("phone drill", "mailbox sketch", "switchboard plan", "line map"))
            row = {"ref": token(rng), "mark": mark, "note": note + " " + token(rng)}
            section["rows"].append(row)
            for kind, keys in zip(KINDS, FIELDS[role]):
                # A missing field can make an edit an intentional no-op.
                if rng.randrange(10):
                    key = rng.choice(keys)
                    row[key] = ("tone " if kind == "phone" else "slot ") + token(rng)
                    index.append((len(sections) - 1, row_no, key, role, kind, mark))
    return {"edition": token(rng), "note": "switchboard proof " + token(rng), "sections": sections}, index


def operation(roles=ROLES, kinds=("phone",), marks=("plain", "starred")):
    return (set(roles), set(kinds), set(marks))


def make_request(rng, family, flip):
    role, other = rng.sample(("guest", "host"), 2)
    labels = {
        "guest": rng.choice(("attendees", "guests", "participants")),
        "host": rng.choice(("hosts", "facilitators", "conveners")),
        "office": rng.choice(("organization", "office", "front desk")),
    }
    group = labels[role]
    channel = rng.choice(KINDS)
    field = {"phone": rng.choice(("phones", "telephone fields", "extensions")),
             "mail": rng.choice(("mailboxes", "mail slots"))}[channel]
    verb = rng.choice(("omit", "leave out", "strip", "remove"))
    suffix = rng.choice(("Preserve all notes.", "Keep every note.", "Carry over the rest verbatim."))
    if family == "scope":
        scope = ROLES if flip else {role}
        clause = f"{verb} {field} " + ("everywhere" if flip else f"only for {group}")
        if not flip and channel == "phone" and rng.choice((True, False)):
            suffix = "Keep the organization's switchboard and all notes."
        rules = [operation(scope, (channel,))]
    elif family == "exception":
        scope = ROLES - {role} if flip else {role}
        clause = (f"{verb} {field} everywhere except for {group}" if flip else
                  f"for {group} alone, {verb} {field}")
        rules = [operation(scope, (channel,))]
    elif family == "keep_override":
        retained = role if flip else "office"
        clause = f"{verb} {field} in all sections"
        suffix = f"Keep the {field} for {labels[retained]}. Preserve every note."
        rules = [operation(ROLES - {retained}, (channel,))]
    elif family == "mark":
        selected = "plain" if flip else "starred"
        clause = (f"{verb} {field} for {group} except starred entries" if flip else
                  f"{verb} {field} only for starred {group}")
        rules = [operation({role}, (channel,), (selected,))]
    elif family == "two_sections":
        first, second = (other, role) if flip else (role, other)
        clause = (f"{verb} phone fields for {labels[first]} and omit mailboxes "
                  f"for {labels[second]}")
        rules = [operation({first}), operation({second}, ("mail",))]
    elif family == "copy_control":
        clause = "make an unchanged copy" if flip else f"{verb} {field} throughout the packet"
        rules = [] if flip else [operation(kinds=(channel,))]
    elif family == "ambiguous":
        clause = f"{verb} {field} from " + ("that roster" if flip else group)
        if flip:
            return clause.capitalize() + ". Keep all notes.", None
        rules = [operation({role}, (channel,))]
    elif family == "spanish":
        spanish = {"guest": "asistentes", "host": "anfitriones"}
        plural = "teléfonos" if channel == "phone" else "buzones"
        clause = f"omite los {plural} " + (f"de todos salvo los {spanish[role]}" if flip else
                                           f"solo de los {spanish[role]}")
        rules = [operation(ROLES - {role} if flip else {role}, (channel,))]
        return "Prepara una copia. " + clause.capitalize() + ". Conserva todas las notas.", rules
    else:
        # Relational descriptions with an explicit referent, no section title.
        who = {"guest": "those invited to attend", "host": "those running the event"}
        scope = other if flip else role
        clause = f"{verb} {field} only for {who[scope]}"
        rules = [operation({scope}, (channel,))]
    sentences = [clause[0].upper() + clause[1:] + ".", suffix]
    rng.shuffle(sentences)
    return "Prepare a copy. " + " ".join(sentences), rules


def expected(source, index, rules):
    if rules is None:
        return {"action": "clarify", "missing": "section"}
    # Construct an independent concrete omission list from generator-side metadata.
    drops = set()
    for section, row_no, key, role, kind, mark in index:
        if any(role in roles and kind in kinds and mark in marks for roles, kinds, marks in rules):
            drops.add((section, row_no, key))
    sections = []
    for section_no, section in enumerate(source["sections"]):
        rows = [{key: value for key, value in row.items() if (section_no, n, key) not in drops}
                for n, row in enumerate(section["rows"])]
        sections.append(dict(section, rows=rows))
    return {"action": "share_copy", "document": dict(source, sections=sections)}


# Reader dictionaries are separate from the generation-side role/field metadata.
GROUPS = {
    "guest": re.compile(r"\b(?:attendees?|guests?|participants?|asistentes?)\b"),
    "host": re.compile(r"\b(?:hosts?|facilitators?|conveners?|anfitriones?)\b"),
    "office": re.compile(r"\b(?:organi[sz]ations?|offices?|front desk|oficina)\b"),
}
CHANNELS = {
    "phone": re.compile(r"\b(?:phones?|telephones?|dial lines?|extensions?|switchboards?|teléfonos?)\b"),
    "mail": re.compile(r"\b(?:mailboxes|mailbox|mail slots?|buzones|buzón)\b"),
}
REMOVE = r"(?:omit|leave out|strip|remove|drop|withhold|exclude|elimina|omite|retira)"
EACH = re.compile(r"\b(?:everywhere|throughout|all sections|every section|the entire packet|todos)\b")
UNCHANGED = re.compile(r"\b(?:unchanged copy|copy unchanged|without changes|sin cambios)\b")


def matches(lexicon, s):
    return {key for key, pattern in lexicon.items() if pattern.search(s)}


def statements(request):
    return [s.strip() for s in re.split(r"[.;]|\band\s+(?=" + REMOVE + r"\b)", request.lower()) if s.strip()]


def deletion_statements(clauses):
    return [clause for clause in clauses if re.search(r"\b" + REMOVE + r"\b", clause)]


def copy_using(source, should_drop):
    """Readers work only from the visible heading, row and key; retain source order."""
    output = []
    for section in source["sections"]:
        rows = []
        for row in section["rows"]:
            rows.append({k: v for k, v in row.items() if not should_drop(section["heading"], row, k)})
        output.append(dict(section, rows=rows))
    return {"action": "share_copy", "document": dict(source, sections=output)}


def clarify():
    return {"action": "clarify", "missing": "section"}


def baseline(case):
    """Field-name filter, including aliases, preservation clauses and deictic ambiguity."""
    clauses = statements(case["request"])
    drops = deletion_statements(clauses)
    if not drops and not UNCHANGED.search(case["request"].lower()):
        return clarify()
    if any(re.search(r"\b(?:that roster|that list)\b", clause) for clause in drops):
        return clarify()
    protected_text = " ".join(c for c in clauses if re.search(r"\b(?:keep|preserve|conserva)\b", c))
    targets = matches(CHANNELS, " ".join(drops))

    def should_drop(heading, row, key):
        key = key.lower()
        plural = key + ("es" if key.endswith("box") else "s")
        literal_names = r"\b(?:" + re.escape(key) + "|" + re.escape(plural) + r")\b"
        return bool(matches(CHANNELS, key) & targets) and not re.search(literal_names, protected_text)

    return copy_using(case["document"], should_drop)


def scope_of(clause):
    scopes = matches(GROUPS, clause)
    return set(GROUPS) if EACH.search(clause) else scopes


def mark_of(clause):
    if re.search(r"\b(?:unstarred|unmarked|plain)\b", clause):
        return {"plain"}
    if re.search(r"\b(?:starred|marked)\b", clause):
        return {"starred"}
    return {"starred", "plain"}


def candidate(case):
    """Bind edits and exceptions to their own sections and row predicates."""
    clauses = statements(case["request"])
    drops = deletion_statements(clauses)
    if not drops and not UNCHANGED.search(case["request"].lower()):
        return clarify()
    rules = []
    for clause in drops:
        pieces = re.split(r"\b(?:except(?: for)?|apart from|salvo|excepto)\b", clause, maxsplit=1)
        base = pieces[0]
        roles, kinds, marks = scope_of(base), matches(CHANNELS, base), mark_of(base)
        if not roles or not kinds:
            return clarify()
        blocked_roles, blocked_marks = set(), set()
        if len(pieces) == 2:
            blocked_roles = matches(GROUPS, pieces[1])
            blocked_marks = mark_of(pieces[1])
            if blocked_marks == {"starred", "plain"}:
                blocked_marks = set()
            if not blocked_roles and not blocked_marks:
                return clarify()
        rules.append((roles, kinds, marks, blocked_roles, blocked_marks))

    keeps = []
    for clause in clauses:
        if re.search(r"\b(?:keep|preserve|conserva)\b", clause):
            kinds = matches(CHANNELS, clause)
            if kinds:
                keeps.append((scope_of(clause) or set(GROUPS), kinds, mark_of(clause)))

    def should_drop(heading, row, key):
        categories = matches(CHANNELS, key.lower())
        if not categories:
            return False
        section = matches(GROUPS, heading.lower())
        mark = row.get("mark")
        if any(section & roles and categories & kinds and mark in marks for roles, kinds, marks in keeps):
            return False
        for roles, kinds, marks, blocked_roles, blocked_marks in rules:
            if not (roles & section and kinds & categories and mark in marks):
                continue
            # Exception attributes jointly identify a protected entry.
            excluded_section = not blocked_roles or bool(section & blocked_roles)
            excluded_mark = not blocked_marks or mark in blocked_marks
            if (blocked_roles or blocked_marks) and excluded_section and excluded_mark:
                continue
            return True
        return False

    return copy_using(case["document"], should_drop)


FAMILIES = ("scope", "exception", "mark", "two_sections", "copy_control", "ambiguous",
            "spanish", "relational", "keep_override")


def trial(seed: int) -> dict:
    """Adjacent seeds are a matched pair with an identical public source packet."""
    rng = random.Random(seed // 2)
    document, index = source_packet(rng)
    family = rng.choice(FAMILIES)
    request, rules = make_request(rng, family, seed % 2)
    case = {"request": request, "document": document}
    return {"case": case, "gold": expected(document, index, rules), "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
