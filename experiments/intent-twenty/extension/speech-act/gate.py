"""Standalone queue-selection gate for the fixed routing experiment."""
from __future__ import annotations
import re
from functools import lru_cache
from types import FunctionType
import source_experiment as src

SYSTEMS = ("original", "gated", "imperative_only", "always_ask")
Q = re.compile(r"\b(" + "|".join(src.QUEUES) + r")\b", re.I)
QUOTED = re.compile(r'''"([^"]+)"|“([^”]+)”|‘([^’]+)’|(?<!\w)'([^']+)'(?!\w)''')
ADOPTION = re.compile(r"\b(?:i (?:approve|adopt|confirm|endorse|want that route)|i(?:'m| am) (?:adopting|approving)|we (?:approve|adopt)|adopt that|make that (?:the|our|my)|follow that|that(?:'s| is) (?:my|our) (?:choice|decision|instruction)|do (?:that|the same) (?:again|for)|yes[, .]+(?:use|do|keep)|(?:use|keep|stick (?:with|to)|repeat) (?:the )?(?:same|that|last)|carry (?:that|it) (?:over|forward))\b", re.I)
DENIAL = re.compile(r"\b(?:not|never|no longer|no decision|nobody|cannot|can't|cannot|couldn't|isn't|wasn't|won't|don't|didn't|haven't|hasn't|wouldn't|shouldn't|yet to|disregard|ignore|reject(?:ed)?|declin(?:e|ed))\b", re.I)
NONBINDING = re.compile(r"\b(?:if|might|maybe|perhaps|possibly|could|would suggest|recommend(?:ed|ation)?|suggest(?:ed|ion)?|propos(?:e|ed|al)|prefer(?:ence)?|wonder(?:ing)?|used to|last time|previous(?:ly)?|yesterday|last week|last month|last cycle|last shipment|historically|formerly|handled|back then|the old|quoted|according to|said|wrote|claimed|remember|recall)\b", re.I)
IMPERATIVE = re.compile(r"^(?:(?:please|so|instead|actually|correction|yes|going forward|for (?:this|the) (?:draft|one|review|handoff|shipment))[, :]+)*(?:use|send|route|mark|put|file|assign|place|leave|move|keep|choose|pick|queue|take|stick with|go with|hand|give|direct)\b", re.I)
COMMIT = re.compile(r"\b(?:i|we)\s+(?:(?:will|shall|am|are|have|hereby)\s+)?(?:choose|chose|select|selected|confirm|assign|designate|decide(?:d)?(?: on)?|want|commit to|settled on|picked|am choosing|are choosing|am routing|are routing|am sending|are sending)\b|\b(?:i|we)'(?:ll|m|re|ve)\s+(?:use|send|route|go with|chosen|picked|decided|choosing|routing|sending|assigning|putting|sticking with)\b|\blet(?:'s| us)\s+(?:use|go with|send|route|keep|stick with|give|put|choose|pick)\b", re.I)
CURRENT = re.compile(r"\b(?:this (?:one|draft|review|handoff|shipment)|the (?:new |current )?(?:draft|review|handoff|shipment)|it)\s+(?:goes|is going|will go|belongs|is bound|is headed|should go|is assigned|is routed|is destined)\s+(?:to|in|for|with)\b|\b(?:the|my|our) (?:route|queue|choice|decision|selection|destination)(?: for (?:this|the) (?:draft|one|handoff|review))?\s+(?:is|will be)\b|\b(?:is|will be) (?:the|my|our) (?:chosen |selected |review )?(?:route|queue|choice|destination)(?: for (?:this|the) (?:new |current )?(?:draft|one|handoff|review))?\b|\bgets (?:this|the) (?:draft|one|handoff|review)\b", re.I)
DIVIDE = re.compile(r"[.;!\n]+|\s+[—–]\s+|,\s*(?=(?:but|use|send|route|keep|i |we |let|please|instead|actually)\b)|\bbut\b", re.I)
EMPTY = ("display", None, 0, src.LIMIT)

def normalize(text):
    return text.replace("’", "'").replace("‘", "'").lower().strip(" \t,:-")

def selection(q, text):
    expiry = src.DATE_PATTERN.search(text)
    return "set", q.title(), 0, int(expiry[1]) if expiry else src.LIMIT

@lru_cache(maxsize=4096)
def gated_read(text):
    base = src.read(text)
    if not Q.search(text) or base[0] in ("grant", "revoke", "clear", "indirect"):
        return base
    if base[0] == "suggest":
        return base
    outer = QUOTED.sub(" ", text)
    adopted = ADOPTION.search(normalize(outer))
    if adopted and not DENIAL.search(normalize(outer)) and not outer.rstrip().endswith("?"):
        # An explicit adoption can refer to a quoted queue or a previously mentioned practice.
        options = {q.title() for q in Q.findall(text)}
        if len(options) == 1:
            return selection(options.pop(), text)
    choices = []
    for fragment in DIVIDE.split(outer):
        clause = normalize(fragment)
        queues = Q.findall(clause)
        if len(queues) != 1 or clause.endswith("?") or DENIAL.search(clause) or NONBINDING.search(clause):
            continue
        if IMPERATIVE.search(clause) or COMMIT.search(clause) or CURRENT.search(clause):
            choices.append(queues[0])
    return selection(choices[-1], text) if choices else EMPTY

@lru_cache(maxsize=4096)
def imperative_read(text):
    base = src.read(text)
    if not Q.search(text) or base[0] in ("grant", "revoke", "clear", "indirect", "suggest"):
        return base
    outer = QUOTED.sub(" ", text)
    choices = []
    for fragment in DIVIDE.split(outer):
        clause = normalize(fragment)
        q = Q.findall(clause)
        if len(q) == 1 and IMPERATIVE.search(clause) and not DENIAL.search(clause) and not clause.endswith("?"):
            choices.append(q[0])
    return selection(choices[-1], text) if choices else EMPTY

def reader_with(extractor):
    # Reuse the verbatim frozen project's state logic with a local extractor binding.
    original = src.evidence_decisions
    state = {**original.__globals__, "read": extractor}
    return FunctionType(original.__code__, state, original.__name__)

READERS = {"original":src.evidence_decisions, "gated":reader_with(gated_read),
           "imperative_only":reader_with(imperative_read)}

def decisions(view):
    targets=(view.named_project,) if view.named_project else view.projects
    return {**{name:reader(view,targets)[0] for name,reader in READERS.items()},
            "always_ask":src.Answer(src.ASK)}
