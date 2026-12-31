"""Three deterministic readers of a single user message. None opens files."""

import re
from collections import Counter
from dataclasses import dataclass

ROLES = ("choose", "execute", "authorize")
UNKNOWN = "unknown"
# Development vocabulary is intentionally finite. Inflections share a stem.
ACTIONS = {
    "choose": r"pick(?:s|ed|ing)?|choos(?:e[sn]?|ing)|decid(?:e[sd]?|ing)|select(?:s|ed|ing|ion)?|decision|choice|call",
    "execute": (
        r"book(?:s|ed|ing)?|reserv(?:e[sd]?|ing|ation)|order(?:s|ed|ing)?|"
        r"buy(?:s|ing)?|purchas(?:e[sd]?|ing)|publish(?:es|ed|ing)?|"
        r"submit(?:s|ted|ting)?|send(?:s|ing)?|install(?:s|ed|ing)?|"
        r"ship(?:s|ped|ping)?|fil(?:e[sd]?|ing)|pay(?:s|ing)?|"
        r"print(?:s|ed|ing)?|post(?:s|ed|ing)?|apply|appl(?:ies|ied|ying)|"
        r"register(?:s|ed|ing)?|upload(?:s|ed|ing)?|implement(?:s|ed|ing)?"
    ),
    "authorize": (
        r"sign(?:s|ed|ing)?[ -]off|signoff|approv(?:e[sd]?|ing|al)|"
        r"veto(?:es|ed|ing)?|clearance|green light|permission"
    ),
}
ACTION = re.compile("|".join(
    rf"(?P<{role}>\b(?:{words})\b)" for role, words in ACTIONS.items()
), re.I)
ACTOR = re.compile(r"\b(?:[Ii](?=\b)|[Yy]ou(?:rs?)?|[Mm](?:e|ine|y)|[Ww]e|[Uu]s|[Oo]ur(?:s)?|[A-Z][a-z]+)\b")
STOP = set("""a an after all although am among and any as ask at before both but by
can could deciding do does don't each either feel first for from get getting give go
have having here how if in instead it just keep leave let make making maybe my no
nobody none once one only our otherwise please put remember reserve selection send
since so someone somebody still subject that the then there this to until use waiting
when whether while who whoever with without would whichever yes yet you're you'll your
yourself so signing whatever whoever nothing assuming choose pick booking ordering
hold whoever decision go ahead option which as for tell on sign approve let how""".split())
STOP.update(word for word in ("i", "you", "me", "mine", "we", "us", "yours"))
STOP.update("it's i've i'm we'll i'll i've she'll they they're she's he'll that's".split())


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    actor: str


def mentions(text):
    result = []
    for token in ACTOR.finditer(text):
        word = token.group()
        lower = word.lower()
        if lower in {"i", "me", "mine", "my"}:
            actor = "user"
        elif lower in {"you", "your", "yours"}:
            actor = "assistant"
        elif lower in {"we", "us", "our", "ours"}:
            actor = "joint"
        elif lower in STOP or ACTION.fullmatch(word):
            continue
        else:
            actor = word
        result.append(Mention(token.start(), token.end(), actor))
    return result


def clean(text):
    return text.replace("’", "'").replace("“", '"').replace("”", '"')


def nearest_owner(text):
    """Assign each job independently to the closest person to that job word."""
    text = clean(text)
    people = mentions(text)
    owners = {role: UNKNOWN for role in ROLES}
    for job in ACTION.finditer(text):
        if people:
            nearest = min(people, key=lambda p: min(
                abs(p.end - job.start()), abs(p.start - job.end())
            ))
            owners[job.lastgroup] = nearest.actor
    return owners


def whole_task(text):
    """Estimate one project lead by subject salience, then fill all mentioned jobs."""
    text = clean(text)
    owners = {role: UNKNOWN for role in ROLES}
    votes = Counter()
    for clause in re.split(r"[.;,!?]|\bbut\b", text):
        people = mentions(clause)
        jobs = list(ACTION.finditer(clause))
        if not jobs:
            continue
        if people and people[0].start < jobs[0].start():
            votes[people[0].actor] += 2
        elif people:
            votes[people[0].actor] += 1
        else:
            votes["assistant"] += 1
    if votes:
        lead = votes.most_common(1)[0][0]
        for job in ACTION.finditer(text):
            owners[job.lastgroup] = lead
    return owners


def clause_owner(clause, job, carry):
    """Resolve explicit assignment, active subject, or an imperative."""
    prefix = clause[:job.start()]
    suffix = clause[job.end():]
    people = mentions(clause)
    before = [p for p in people if p.end <= job.start()]
    after = [p for p in people if p.start >= job.end()]
    if job.lastgroup == "authorize" and re.search(
        r"\b(?:no(?:body| one)?|without)\s+(?:(?:further|separate|extra|one's|needs to|need for)\s+){0,2}$",
        prefix, re.I
    ):
        return "none"
    if re.search(
        r"\b(either|one of us|someone|somebody|haven't decided who|"
        r"not sure who|whoever|who will|tbd|up in the air)\b", clause, re.I
    ):
        return UNKNOWN
    if re.search(r"\b(?:or|and/or)\b", clause, re.I) and len(set(p.actor for p in people)) > 1:
        return UNKNOWN
    if re.search(r"\b(?:don't|do not|won't|will not|can't|cannot|might|could maybe)\s+(?:\w+\s+){0,2}$", prefix, re.I):
        return UNKNOWN
    if after:
        first = after[0]
        between = clause[job.end():first.start]
        if re.fullmatch(r"\s*(?:(?:it|that|this)\s+)?(?:to|by|with|is up to|is down to|belongs to|is for|is)\s*", between, re.I):
            return first.actor
        if re.search(r"\b(?:leave|leaving|up to)\b", prefix, re.I) and re.search(r"\bto\s*$", between, re.I):
            return first.actor
    if before:
        nearest = before[-1]
        tail = prefix[nearest.end:]
        if nearest.actor == "joint" and not re.search(r"\b(?:together|jointly|both|between us)\b", clause, re.I):
            return UNKNOWN
        # A pending agent in a passive is unknown unless its by-phrase matched.
        if re.search(r"\b(?:will|should|can|may|must|to) be\s*$", tail, re.I):
            return UNKNOWN
        return nearest.actor
    if re.fullmatch(r"\s*(?:(?:please|kindly|then|just|go ahead and)\s+)?", prefix, re.I):
        if re.search(r"\b(?:is|will be|needs|requires|remains)\b", suffix, re.I):
            return UNKNOWN
        return carry or "assistant"
    return UNKNOWN


def action_roles(text):
    assignments = {role: set() for role in ROLES}
    for segment in re.split(r"[.!?;,]|\b(?:but|while|once|after|before|then)\b", clean(text), flags=re.I):
        carry = None
        for clause in re.split(r"\band\b", segment, flags=re.I):
            jobs = list(ACTION.finditer(clause))
            for job in jobs:
                owner = clause_owner(clause, job, carry)
                if owner != UNKNOWN:
                    assignments[job.lastgroup].add(owner)
                    carry = owner
    return {
        role: next(iter(owners)) if len(owners) == 1 else UNKNOWN
        for role, owners in assignments.items()
    }
