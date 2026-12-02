"""Historical decision retrieval from a shuffled revision register."""

import random
import re
from datetime import date, timedelta


CATALOG = {
    "loan period": ("7 days", "14 days", "21 days", "28 days", "35 days"),
    "renewal limit": ("no renewals", "one renewal", "two renewals", "three renewals"),
    "hold window": ("24 hours", "48 hours", "72 hours", "96 hours"),
    "replacement fee": ("$12", "$25", "$40", "$50", "$65"),
    "guest allowance": ("one guest", "two guests", "three guests", "four guests"),
}
FAMILIES = (
    "ordinary", "late_first_notice", "backdated_revision", "withdrawn_later",
    "withdrawn_before_cutoff", "revised_then_withdrawn", "effective_date_moved",
    "advance_notice", "corrected_hindsight", "no_publication_yet",
    "prior_to_coverage", "ambiguous_as_of", "missing_effective_date",
    "contemporaneous", "archivist_idiom", "later_withdrawal_of_older_revision",
    "prospective_snapshot",
)

# A query can contain a date unrelated to either selection clock.
MONTHS = "January February March April May June July August September October November December".split()
DATE_TOKEN = re.compile(
    r'\b(?:\d{4}-\d{2}-\d{2}|\d{1,2} (?:' + '|'.join(MONTHS) + r') \d{4})\b',
    re.I,
)
VALID_MARK = re.compile(r'(?:in force on|effective on|covering|applied on|governing|for service on)\s*$', re.I)
KNOWN_MARK = re.compile(r'(?:on file by|register closed on|recorded through|known by|as it stood on|published by)\s*$', re.I)


def _iso(token):
    if "-" in token:
        return token
    day, month, year = token.split()
    return date(int(year), MONTHS.index(month.title()) + 1, int(day)).isoformat()


def _read(case):
    query = case["request"].lower()
    subjects = [name for name in case["directory"] if name in query]
    if len(subjects) != 1:
        return {"action": "clarify", "field": "rule"}
    valid = known = None
    dates = list(DATE_TOKEN.finditer(query))
    for match in dates:
        prefix = query[:match.start()]
        if VALID_MARK.search(prefix):
            valid = _iso(match.group())
        if KNOWN_MARK.search(prefix):
            known = _iso(match.group())
    if valid and any(term in query for term in ("today", "current archive", "full register")):
        known = case["export_date"]
    if valid and any(term in query for term in ("at the time", "on that same day")):
        known = valid
    if not valid and not known:
        return {"action": "clarify", "field": "date roles"}
    if not valid:
        return {"action": "clarify", "field": "effective date"}
    if not known:
        return {"action": "clarify", "field": "knowledge cutoff"}
    return subjects[0], valid, known


def _select(events, valid, known):
    """Resolve active revisions and then choose the most specific effective date."""
    withdrawn = {e["version"] for e in events if e["kind"] == "withdraw"}
    active = {}
    for event in events:
        if event["kind"] == "issue" and event["version"] not in withdrawn:
            previous = active.get(event["notice"])
            if previous is None or (event["recorded"], event["version"]) > (previous["recorded"], previous["version"]):
                active[event["notice"]] = event
    eligible = [e for e in active.values() if e["effective"] <= valid and e["recorded"] <= known]
    if not eligible:
        return {"action": "no record"}
    chosen = max(eligible, key=lambda e: (e["effective"], e["recorded"], e["version"]))
    return {"action": "retrieve", "version": chosen["version"], "decision": chosen["decision"]}


def baseline(case):
    parsed = _read(case)
    if isinstance(parsed, dict):
        return parsed
    subject, valid, known = parsed
    # Effective-date index of the current catalog with a publication-date ceiling.
    events = [event for event in case["events"] if event["rule"] == subject]
    return _select(events, valid, known)


def candidate(case):
    parsed = _read(case)
    if isinstance(parsed, dict):
        return parsed
    subject, valid, known = parsed
    # Reconstruct which revisions and withdrawals had arrived by the requested cutoff.
    events = [e for e in case["events"] if e["rule"] == subject and e["recorded"] <= known]
    return _select(events, valid, known)


def _dated(rng, day):
    if rng.randrange(2):
        return day.isoformat()
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def _request(rng, family, subject, service, cutoff, unrelated):
    s = _dated(rng, service)
    k = _dated(rng, cutoff)
    if family == "ambiguous_as_of":
        return rng.choice([
            f"What was the {subject} as of {s}?",
            f"Looking back to {s}, can you pull the {subject}?",
        ])
    if family == "missing_effective_date":
        return f"From the material on file by {k}, could you retrieve the {subject}?"
    if family == "corrected_hindsight":
        return rng.choice([
            f"According to today's corrected record, which {subject} applied on {s}?",
            f"Pull the {subject} effective on {s} from the full register.",
        ])
    if family == "contemporaneous":
        return rng.choice([
            f"Which {subject} applied on {s}, based on what we knew at the time?",
            f"Give me the {subject} in force on {s} from records available on that same day.",
        ])
    if family == "archivist_idiom":
        return rng.choice([
            f"Put yourself at the desk on {k}. What would you have quoted for the {subject} for a visit dated {s}?",
            f"The archive door shut on {k}. What {subject} would it show for someone who came in on {s}?",
        ])
    wording = rng.choice([
        f"What {subject} was in force on {s} according to documents on file by {k}?",
        f"The register closed on {k}. Which {subject} applied on {s}?",
        f"Using only material recorded through {k}, pull the {subject} effective on {s}.",
        f"I need the {subject} governing {s}, using what was known by {k}.",
        f"Consult the catalog as it stood on {k} for the {subject} covering {s}.",
        f"Look up the {subject} for service on {s}. Only use notices published by {k}.",
    ])
    if rng.randrange(4) == 0:
        wording = f"Our ticket was filed on {_dated(rng, unrelated)}. " + wording
    return wording


def _build(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    subject, other = rng.sample(sorted(CATALOG), 2)
    values = rng.sample(CATALOG[subject], 4)
    origin = date(2018, 1, 1) + timedelta(days=rng.randrange(2700))

    def day(offset):
        return origin + timedelta(days=offset)

    def span(start, stop):
        return rng.randint(start, stop)

    service = span(20, 25)
    cutoff = span(28, 34)
    exported = span(59, 72)
    labels = iter(rng.sample(range(100, 990), 16))
    events = []

    def issue(rule, notice, value, effective, recorded):
        version = f"V{next(labels)}"
        events.append({"kind": "issue", "rule": rule, "notice": notice, "version": version,
                       "decision": value, "effective": day(effective).isoformat(), "recorded": day(recorded).isoformat()})
        return {"action": "retrieve", "version": version, "decision": value}

    def withdraw(rule, revision, when):
        events.append({"kind": "withdraw", "rule": rule, "version": revision["version"],
                       "recorded": day(when).isoformat()})

    old, notice, distractor, future, background = (f"N{next(labels)}" for _ in range(5))
    old_recorded = span(36, 38) if family == "no_publication_yet" else span(-6, 1)
    first = issue(subject, old, values[0], span(-14, -7), old_recorded)
    effective = span(5, 10)
    recorded = span(11, 14)
    if family == "prospective_snapshot":
        cutoff = span(2, 4)
        if rng.randrange(2):
            recorded = span(-1, 1)
    if family in ("no_publication_yet", "late_first_notice"):
        recorded = span(40, 46)
    if family == "advance_notice":
        effective = span(35, 42)
    original = issue(subject, notice, values[1], effective, recorded)
    wanted = original

    # Gold is assigned from the causal scenario constructed below. The generator
    # never reads the query text, replays events, or calls a prediction function.
    if family in ("advance_notice", "late_first_notice"):
        wanted = first
    elif family == "prospective_snapshot" and recorded > cutoff:
        wanted = first
    elif family in ("backdated_revision", "corrected_hindsight", "contemporaneous"):
        replacement = issue(subject, notice, values[2], effective - span(0, 3), span(40, 48))
        if family == "corrected_hindsight":
            wanted = replacement
    elif family == "effective_date_moved":
        issue(subject, notice, values[2], span(35, 39), span(16, 19))
        wanted = first
    elif family == "withdrawn_later":
        withdraw(subject, original, span(40, 48))
    elif family == "withdrawn_before_cutoff":
        withdraw(subject, original, span(15, 19))
        wanted = first
    elif family == "revised_then_withdrawn":
        wanted = issue(subject, notice, values[2], effective, span(15, 19))
        withdraw(subject, wanted, span(40, 48))
    elif family == "later_withdrawal_of_older_revision":
        wanted = issue(subject, notice, values[2], effective, span(15, 19))
        withdraw(subject, original, span(40, 48))
    elif family in ("no_publication_yet", "prior_to_coverage"):
        if family == "prior_to_coverage":
            service = span(-27, -16)
        wanted = {"action": "no record"}
    elif family == "ambiguous_as_of":
        wanted = {"action": "clarify", "field": "date roles"}
    elif family == "missing_effective_date":
        wanted = {"action": "clarify", "field": "effective date"}

    # Auxiliary records compete on subject, effective date, publication date and
    # withdrawal. They cannot change the hand-specified outcome above.
    noise = issue(other, distractor, rng.choice(CATALOG[other]), span(4, 17), span(9, 18))
    if rng.randrange(2):
        withdraw(other, noise, span(20, 48))
    issue(subject, future, values[3], span(49, 58), span(3, 21) if family != "no_publication_yet" else span(39, 48))
    if rng.randrange(2) and family not in ("prior_to_coverage", "no_publication_yet"):
        issue(subject, background, rng.choice(values), span(-33, -21), span(-17, -9))
    rng.shuffle(events)
    case = {"directory": sorted((subject, other)), "export_date": day(exported).isoformat(),
            "request": _request(rng, family, subject, day(service), day(cutoff), day(span(51, 58))),
            "events": events}
    return case, wanted, family


def trial(seed):
    case, gold, family = _build(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case), "candidate": candidate(case), "slice": family}
