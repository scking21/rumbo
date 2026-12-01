"""Deterministic research readers. Inference consumes only the supplied record."""
import re

READY, BLOCKED, UNKNOWN = "ready", "blocked", "unresolved"
VALUES = {True: READY, False: BLOCKED, None: UNKNOWN}


def mentions(text, signals):
    terms = []
    for i, name in enumerate(signals):
        match = re.search(r"\b" + re.escape(name.casefold()) + r"\b", text.casefold())
        if match:
            terms.append((match.start(), match.end(), i))
    return sorted(terms)


def parse_policy(instruction, signals):
    """A deliberately limited grammar for named checks in an operations workflow."""
    text = instruction.casefold().split(".")[0]
    words = mentions(text, signals)
    if not words:
        return None
    leaves = [i for _, _, i in words]
    if "unless" in text:
        if len(leaves) != 1 or not re.search(r"\bunless\b", text[:words[0][0]]):
            return None
        # Explicit silence defaults only. An unqualified 'unless' is ambiguous here.
        whole = instruction.casefold()
        if any(phrase in whole for phrase in ("on file", "silence counts as clear", "silence is clearance")):
            return ["unless_filed", leaves[0]]
        if any(phrase in whole for phrase in ("get a reading", "check first", "confirm whether", "wait for a report")):
            return ["not", leaves[0]]
        return None
    if not re.search(r"\b(when|if|once|after|requires?|until|provided)\b", text):
        return None
    if len(leaves) == 1:
        return leaves[0]
    if len(leaves) == 2:
        between = text[words[0][1]:words[1][0]]
        if " but only if " in between:
            return ["and", *leaves]
        for sep in ("and", "or"):
            if re.search(r"\b" + sep + r"\b", between):
                return [sep, *leaves]
        return None
    if len(leaves) == 3:
        a, b, c = leaves
        first_gap = text[words[0][1]:words[1][0]]
        second_gap = text[words[1][1]:words[2][0]]
        if "and either" in first_gap and "or" in second_gap:
            return ["and", a, ["or", b, c]]
        if "or" in first_gap and re.search(r"\b(as long as|provided|but only if)\b", second_gap):
            return ["and", ["or", a, b], c]
    return None


def parse_report(report, signals):
    text = report["text"].casefold()
    terms = mentions(text, signals)
    if len(terms) != 1 or "?" in text:
        return None
    if re.search(r"\b(withdraw|retract|disregard|strike)\b", text):
        kind = "withdraw"
    elif re.search(r"\b(pending|expected|forecast|hope|might|should|probably|tomorrow)\b", text):
        return None
    elif re.search(r"\b(denied|refused|rejected|absent|inactive|off|negative|not (approved|granted|in effect|active|filed)|no longer active)\b", text):
        kind = "no"
    elif re.search(r"\b(approved|granted|active|in effect|filed|confirmed|came through|signed off|on record|positive)\b", text):
        kind = "yes"
    else:
        return None
    return [terms[0][2], report["source"], kind]


def project(events):
    current = {}
    for row in events:
        if row is None:
            continue
        atom, source, kind = row
        key = (atom, source)
        if kind == "withdraw":
            current.pop(key, None)
        else:
            current[key] = kind == "yes"
    grouped = {}
    for (atom, _), value in current.items():
        grouped.setdefault(atom, set()).add(value)
    return grouped


def value(atom, readings, default=None):
    evidence = readings.get(atom, set())
    if not evidence:
        return default
    if len(evidence) == 1:
        return next(iter(evidence))
    return None


def combine(op, args):
    if op == "and":
        return False if False in args else None if None in args else True
    if op == "or":
        return True if True in args else None if None in args else False
    raise ValueError(op)


def resolve(tree, readings, arm):
    """Missing readings start out unknown except where the user supplied a default."""
    missing = []

    def read(atom, default=None):
        state = value(atom, readings, default)
        if state is None:
            missing.append(atom)
            if arm != "three_valued":
                return False
        return state

    def visit(node):
        if isinstance(node, int):
            return read(node)
        op, *children = node
        if op in {"not", "unless_filed"}:
            state = read(children[0], False if op == "unless_filed" else None)
            return None if state is None else not state
        return combine(op, [visit(child) for child in children])

    if tree is None:
        return UNKNOWN
    result = visit(tree)
    if missing and (arm == "complete_checklist" or (arm == "status_board" and not result)):
        return UNKNOWN
    return VALUES[result]


def from_text(instruction, signals, reports, arm):
    policy = parse_policy(instruction, signals)
    updates = [parse_report(row, signals) for row in reports]
    return resolve(policy, project(updates), arm), policy, updates
