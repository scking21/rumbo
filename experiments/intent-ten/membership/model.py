"""Rosters are complete desk reports. Inputs are public records and an instruction."""

import re


STAGES = ("request", "close", "dispatch")
CLOCKS = {
    "request": (
        r"\b(?:currently|right now|as of now|as I ask|today's|at the time of this request)\b",
        r"\b(?:at|when I made) (?:the |this )?request\b",
    ),
    "close": (
        r"\b(?:at (?:the )?clos(?:e|ing)|on closure|when (?:it|the list|the roster) closes)\b",
        r"\bclosing (?:list|roster|sheet)\b",
    ),
    "dispatch": (
        r"\b(?:at dispatch|at send time|when (?:it goes out|you send(?: it)?))\b",
        r"\bdispatch(?:-time)? (?:list|roster|sheet)\b",
    ),
}


def clock(words):
    matches = [stage for stage, patterns in CLOCKS.items()
               if any(re.search(pattern, words, re.I) for pattern in patterns)]
    return matches[0] if len(matches) == 1 else None


def parse(message):
    text = message.strip().rstrip(".")
    if re.search(r"\b(?:do not send|don't send|send (?:it |a proof )?to nobody)\b", text, re.I):
        return {"audience": "cancel"}
    parts = re.split(r"\s*[,;]?\s*\b(?:except|excluding|apart from|but leave out)\b\s*",
                     text, maxsplit=1, flags=re.I)
    main = parts[0]
    exception = parts[1] if len(parts) == 2 else ""
    if re.search(r"\b(?:contributors?|contributed|credited|credits)\b", main, re.I):
        audience = "credits"
    elif re.search(r"\b(?:on (?:this|the) draft|list|roster|sheet|listed)\b", main, re.I):
        audience = "roster"
    else:
        return None
    # Competing possible antecedents of "them" cannot identify one audience.
    if re.search(r"\bthem\b", main, re.I) and re.search(r"\b(?:auditors?|contributors?)\b", main, re.I) and re.search(r"\b(?:roster|list)\b", main, re.I):
        return None
    stage = clock(main)
    printed = bool(re.search(r"\b(?:as printed|printed names|printed sheet)\b", main, re.I))
    if printed and stage is None:
        return None
    has_role = False
    role_stage = None
    names = set()
    if exception:
        has_role = bool(re.search(r"\b(?:auditors?|auditing)\b", exception, re.I))
        role_stage = clock(exception)
        names = set(re.findall(r"\b[A-Z][a-z]+\b", exception))
        if not has_role and not names:
            return None
    return {"audience": audience, "stage": stage, "printed": printed,
            "has_role": has_role, "role_stage": role_stage, "names": names}


def snapshot(log, source, effective, available):
    result = None
    for row in log:
        if (row["source"] == source and row["for"] == effective
                and STAGES.index(row["seen"]) <= STAGES.index(available)):
            result = set(row["names"])
    return result


def evaluate_at(rule, log, arm, stage):
    audience = rule["audience"]
    if audience == "credits":
        audience_names = set()
        for interval in STAGES[:STAGES.index(stage) + 1]:
            report = snapshot(log, "credits", interval, stage if arm == "frozen" else "dispatch")
            if report is None:
                return None
            audience_names.update(report)
    else:
        read_at = stage if rule["printed"] or arm == "frozen" else "dispatch"
        audience_names = snapshot(log, "roster", stage, read_at)
        if audience_names is None:
            return None
    eligible = audience_names - rule["names"]
    if rule["has_role"] and eligible:
        role_stage = rule["role_stage"] or stage
        read_at = role_stage if arm == "frozen" else "dispatch"
        exclusions = snapshot(log, "auditors", role_stage, read_at)
        if exclusions is None:
            return None
        eligible -= exclusions
    return frozenset(eligible)


def predict(message, log, arm):
    rule = parse(message)
    if rule is None:
        return {"status": "unknown", "names": []}
    if rule["audience"] == "cancel":
        return {"status": "no_action", "names": []}
    if rule["audience"] == "credits":
        stages = (rule["stage"] or "dispatch",)
    elif arm == "live" and not rule["printed"]:
        stages = ("dispatch",)
    else:
        stages = (rule["stage"],) if rule["stage"] else STAGES
    possible = {evaluate_at(rule, log, arm, stage) for stage in stages}
    if len(possible) != 1 or None in possible:
        return {"status": "unknown", "names": []}
    names = sorted(possible.pop())
    return {"status": "deliver" if names else "no_action", "names": names}
