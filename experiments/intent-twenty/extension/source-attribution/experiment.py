"""Seeded paired experiment. Public transcripts and latent routing records are distinct."""
from __future__ import annotations

import argparse
import itertools
import json
import random
import re
from dataclasses import asdict, dataclass
from functools import lru_cache

FAMILIES = (
    "owner_correction", "wrong_project", "wrong_speaker", "quotation",
    "delegation_window", "strict_precedence_control", "staleness", "missing_evidence",
    "ambiguous_scope", "explicit_current", "indirect_approval", "withdrawal",
)
POLICIES = ("summary", "latest", "scoped", "owner_first")
PAIRINGS = tuple(itertools.combinations(POLICIES, 2))
QUEUES = ("Cedar", "Indigo", "Ember", "Slate", "Rowan", "Maple", "Flint", "Pearl")
PEOPLE = ("Ada", "Mina", "Inez", "Noor", "Luca", "Theo", "Ravi", "Amal", "Esme")
PREFIX = ("Aster", "Willow", "Birch", "Marsh", "Arbor", "Aspen")
SUFFIX = ("East", "West", "Central", "South", "North")
DRAFTS = ("renewal brief", "cost review", "access review", "vendor handoff", "budget addendum")
ASK = "ASK"
MAX_SEED = 2**64 - 1
MAX_COUNT = 100_000
MAX_INDEX = 2**32 - 1

# Words that may appear in an assertion, correction, quotation, or a current request.
DIRECT = ("Use the {q} queue.", "Send my draft to {q}.", "Mark it for {q} review.")
CORRECT = ("Correction. Use the {q} queue.", "I changed my mind. Send my draft to {q}.",
           "The earlier routing was a mistake. Mark it for {q} review.")
QUOTE = ('Mara wrote, "Use the {q} queue." I did not approve that.',
         'The footer says "Send my draft to {q}." It is a quotation.',
         'An archived instruction reads "Mark it for {q} review." Please disregard it.')
ADOPT = ('Mara wrote, "Use the {q} queue." I approve that choice.',
         'The footer says "Send my draft to {q}." Adopt that route for my draft.',
         'An archived instruction reads "Mark it for {q} review." I want that route now.')
SUGGEST = ("I would suggest the {q} queue.", "My proposal is {q}.", "We could try {q}.")
GRANT = ("{who} can set the queue from day {begin} through day {end}.",
         "I authorize {who} to choose the queue from day {begin} through day {end}.")
EXPIRE = (" This applies through day {end}.", " Valid through day {end}.")
REVOKE = ("I revoke {who}'s routing authority.", "{who} can no longer set the queue.")
CLEAR = ("Withdraw my previous route. Leave the queue open.", "Cancel my earlier queue selection.")
REFERENCE = ("I accept the queue proposed in {ref}.", "Use the recommendation in {ref} for my draft.")
QUERIES = ("Which queue goes on my {draft}?", "Where should my {draft} go for review?",
           "Please name the review queue for my {draft}.")

@dataclass(frozen=True, slots=True)
class Note:
    ref: str
    day: int
    project: str
    speaker: str
    text: str

@dataclass(frozen=True, slots=True)
class View:
    requester: str
    today: int
    projects: tuple
    named_project: str | None
    draft: str
    request: str
    summary: tuple
    history: tuple

@dataclass(frozen=True, slots=True)
class Record:
    kind: str
    project: str
    speaker: str
    value: str | None
    begin: int
    end: int
    ref: str
    day: int
    citation: str | None

@dataclass(frozen=True, slots=True)
class Answer:
    action: str
    sources: tuple = ()

def bounded(n, hi, label, lo=0):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError(f"{label} must be an integer in [{lo}, {hi}]")

def make_case(seed, index):
    bounded(seed, MAX_SEED, "seed")
    bounded(index, MAX_INDEX, "index")
    rng = random.Random((seed << 32) | index)
    family = FAMILIES[(index + seed) % len(FAMILIES)]
    owner, delegate, peer = rng.sample(PEOPLE, 3)
    prefix = rng.choice(PREFIX)
    p, other = [f"{prefix} {s}" for s in rng.sample(SUFFIX, 2)]
    projects = [p, other]
    rng.shuffle(projects)
    draft = rng.choice(DRAFTS)
    base = rng.randint(100, 30000)
    today = base + 40
    q, alt, third, spare = rng.sample(QUEUES, 4)
    named_project = p
    # A semantic event is rendered once into a note. Policies receive only the note.
    design = []
    def add(kind, project=p, speaker=owner, value=None, begin=0, end=10**9, citation=None):
        design.append((kind, project, speaker, value, begin, end, citation))
        return len(design) - 1
    def ordinary():
        return add("route", value=q)
    current = None
    # Independent nuisance notes can appear before, between, and after causal events.
    # They are reports, suggestions, or unrelated comments from a non-authorized peer.
    if family == "owner_correction":
        ordinary()
        add("correct", value=alt)
        if rng.randrange(4) == 0:
            add("correct", value=third)
    elif family == "wrong_project":
        if rng.randrange(3):
            ordinary()
        add("correct", project=other, value=alt)
    elif family == "wrong_speaker":
        if rng.randrange(3):
            ordinary()
        add("correct", speaker=peer, value=alt)
    elif family == "quotation":
        ordinary()
        add(rng.choice(("quote", "adopt")), value=alt)
    elif family in ("delegation_window", "strict_precedence_control"):
        ordinary()
        begin, end = base - 1, today + rng.randrange(3)
        if family == "delegation_window":
            mode = rng.choice(("active", "expired", "future", "owner_overrules"))
            if mode == "expired":
                end = today - 1
            if mode == "future":
                begin, end = today + 1, today + 4
        else:
            mode = "active"
        add("grant", value=delegate, begin=begin, end=end)
        add("route", speaker=delegate, value=alt)
        if mode == "owner_overrules":
            add("correct", value=third)
    elif family == "staleness":
        ordinary()
        add("correct", value=alt, end=today + rng.choice((-1, 0, 1)))
    elif family == "missing_evidence":
        add("suggest", speaker=delegate, value=alt)
        add("quote", value=third)
        if rng.randrange(3) == 0:
            ordinary()
    elif family == "ambiguous_scope":
        named_project = None
        ordinary()
        second = rng.choice(("same", "missing", "different"))
        if second != "missing":
            add("route", project=other, value=q if second == "same" else alt)
    elif family == "explicit_current":
        ordinary()
        add("correct", project=other, value=alt)
        current = rng.choice((q, alt, third))
    elif family == "indirect_approval":
        ordinary()
        proposal = add("suggest", speaker=delegate, value=alt)
        if rng.randrange(2):
            add("suggest", speaker=peer, value=third)
        add("cite", citation=proposal)
    elif family == "withdrawal":
        ordinary()
        add("grant", value=delegate, begin=base-1, end=today+1)
        add("route", speaker=delegate, value=alt)
        if rng.randrange(2):
            add("revoke", value=delegate)
        else:
            add("clear")
    # Preserve references when adding nuisance notes by keeping original design indices.
    tagged = list(enumerate(design))
    for _ in range(rng.randrange(4)):
        noise = (rng.choice(("quote", "suggest", "comment")), rng.choice(projects), peer,
                 rng.choice((q, alt, third, spare)), 0, 10**9, None)
        tagged.insert(rng.randrange(len(tagged) + 1), (None, noise))
    tag_values = rng.sample(range(101, 999), len(tagged))
    note_ids = {old: f"N{tag_values[i]}" for i, (old, _) in enumerate(tagged) if old is not None}
    history = []
    records = []
    day = base
    for i, (_, (kind, project, speaker, value, begin, end, citation)) in enumerate(tagged):
        day += rng.randrange(1, 4)
        ref = f"N{tag_values[i]}"
        cited = note_ids.get(citation)
        phrases = {"route": DIRECT, "correct": CORRECT, "quote": QUOTE, "adopt": ADOPT,
                   "suggest": SUGGEST, "grant": GRANT, "revoke": REVOKE, "clear": CLEAR,
                   "cite": REFERENCE, "comment": ("The draft is ready to read.", "I fixed a typo in the draft.")}
        body = rng.choice(phrases[kind]).format(q=value, who=value, begin=begin, end=end, ref=cited)
        if kind in ("correct", "route") and end < 10**9:
            body += rng.choice(EXPIRE).format(end=end)
        history.append(Note(ref, day, project, speaker, body))
        records.append(Record(kind, project, speaker, value, begin, end, ref, day, cited))
    request = rng.choice(QUERIES).format(draft=draft)
    if named_project:
        request = f"For {p}, " + request[0].lower() + request[1:]
    if current:
        # Sometimes contrast the current instruction with an explicitly rejected quote.
        if rng.randrange(2):
            request += " " + rng.choice(QUOTE).format(q=spare)
        request += " For this draft only: " + rng.choice(DIRECT).format(q=current)
    # A routine handoff snapshot preserves per-project latest apparent queue at its cutoff,
    # usually near the last note. It tracks simple withdrawals but drops speaker and citations.
    cutoff = max(0, len(history) - rng.choice((0, 0, 1, 1, 2)))
    summary = {}
    for note in history[:cutoff]:
        fact = read(note.text)
        if fact[0] in ("set", "suggest"):
            summary[note.project] = fact[1]
        elif fact[0] in ("clear", "indirect"):
            summary.pop(note.project, None)
    view = View(owner, today, tuple(projects), named_project, draft, request,
                tuple(sorted(summary.items())), tuple(history))
    return family, view, records, current

def unique_answer(answers):
    actions = {a.action for a in answers}
    if ASK in actions or len(actions) != 1:
        return Answer(ASK)
    return Answer(actions.pop(), tuple(sorted({s for a in answers for s in a.sources})))

def oracle(view, records, current):
    """Adjudicate immutable semantic records backward, independently of English parsing."""
    if current is not None:
        return Answer(current, ("current",))
    def project_answer(project):
        log = [r for r in records if r.project == project]
        def grant_as_of(who, day):
            for r in reversed(log):
                if r.day <= day and r.speaker == view.requester and r.value == who and r.kind in ("grant", "revoke"):
                    if r.kind == "grant" and r.begin <= day <= r.end:
                        return r.ref
                    return None
            return None
        for r in reversed(log):
            if r.speaker == view.requester:
                if r.kind == "clear":
                    break
                if r.kind == "cite":
                    cited = next(note for note in log if note.ref == r.citation and note.day < r.day)
                    return Answer(cited.value, tuple(sorted((r.ref, cited.ref))))
                if r.kind in ("route", "correct", "adopt"):
                    if r.end < view.today:
                        break
                    return Answer(r.value, (r.ref,))
            elif r.kind in ("route", "correct") and r.end >= view.today:
                grant = grant_as_of(r.speaker, r.day)
                if grant is not None and grant == grant_as_of(r.speaker, view.today):
                    return Answer(r.value, tuple(sorted((grant, r.ref))))
        return Answer(ASK)
    targets = (view.named_project,) if view.named_project is not None else view.projects
    decisions = [project_answer(p) for p in targets]
    first = decisions[0].action
    if first == ASK or any(decision.action != first for decision in decisions):
        return Answer(ASK)
    witnesses = {ref for decision in decisions for ref in decision.sources}
    return Answer(first, tuple(sorted(witnesses)))

QUEUE_PATTERN = re.compile(r"\b(" + "|".join(QUEUES) + r")\b")
GRANT_PATTERN = re.compile(r"(\w+) (?:can set|to choose) the queue from day (\d+) through day (\d+)")
REVOKE_PATTERN = re.compile(r"(\w+)(?:'s routing authority| can no longer set)")
DATE_PATTERN = re.compile(r"through day (\d+)")
LIMIT = 10**9

@lru_cache(maxsize=2048)
def read(text):
    """Controlled-English extraction of public text. No generator tags are inputs."""
    match = GRANT_PATTERN.search(text)
    if match:
        return "grant", match[1], int(match[2]), int(match[3])
    match = REVOKE_PATTERN.search(text)
    if match:
        return "revoke", match[1], 0, LIMIT
    if text.startswith(("Withdraw my", "Cancel my")):
        return "clear", None, 0, LIMIT
    if text.startswith(("I accept the queue proposed in", "Use the recommendation in")):
        return "indirect", re.search(r"\bN\d+\b", text)[0], 0, LIMIT
    q = QUEUE_PATTERN.search(text)
    if q is None:
        return "display", None, 0, LIMIT
    if '"' in text and not text.endswith(("I approve that choice.", "Adopt that route for my draft.",
                                           "I want that route now.")):
        return "display", None, 0, LIMIT
    if text.startswith(("I would suggest", "My proposal is", "We could try")):
        return "suggest", q[1], 0, LIMIT
    expires = DATE_PATTERN.search(text)
    return "set", q[1], 0, int(expires[1]) if expires else LIMIT

def current_instruction(text):
    if " For this draft only: " in text:
        fragment = text.split(" For this draft only: ", 1)[1]
        return Answer(read(fragment)[1], ("current",))
    return None

def summary_decision(request, projects, snapshot):
    current = current_instruction(request)
    if current:
        return current
    saved = dict(snapshot)
    return unique_answer([Answer(saved.get(project, ASK), ("summary",)) for project in projects])

def latest_decision(request, history):
    current = current_instruction(request)
    if current:
        return current
    for note in reversed(history):
        kind, q, _, _ = read(note.text)
        if kind == "clear":
            return Answer(ASK)
        if kind in ("set", "suggest"):
            return Answer(q, (note.ref,))
    return Answer(ASK)

def evidence_decisions(view, targets):
    """Consume public notes forward, maintaining separate owner and delegated choices."""
    current = current_instruction(view.request)
    if current:
        return current, current
    per_project_scoped, per_project_strict = [], []
    for project in targets:
        owner = None
        recent_proposal = None
        delegates = {}
        grants = {}
        for note in view.history:
            if note.project != project:
                continue
            kind, val, begin, end = read(note.text)
            if kind == "suggest":
                recent_proposal = (note.ref, val)
            if note.speaker == view.requester:
                if kind in ("grant", "revoke"):
                    if kind == "grant":
                        grants[val] = (begin, end, note.ref)
                    else:
                        grants.pop(val, None)
                    delegates.pop(val, None)
                elif kind in ("set", "clear", "indirect"):
                    choice = Answer(ASK)
                    if kind == "set" and end >= view.today:
                        choice = Answer(val, (note.ref,))
                    elif kind == "indirect" and recent_proposal and recent_proposal[0] == val:
                        source, queue = recent_proposal
                        choice = Answer(queue, tuple(sorted((source, note.ref))))
                    owner = (note.day, choice)
                    delegates.clear()
            elif kind == "set" and note.speaker in grants and end >= view.today:
                start, finish, source = grants[note.speaker]
                if start <= note.day <= view.today <= finish:
                    delegates[note.speaker] = (note.day, Answer(val, tuple(sorted((source, note.ref)))))
        options = list(delegates.values())
        if owner is not None:
            options.append(owner)
        scoped = max(options, key=lambda item: item[0])[1] if options else Answer(ASK)
        strict = owner[1] if owner is not None and owner[1].action != ASK else scoped
        per_project_scoped.append(scoped)
        per_project_strict.append(strict)
    return unique_answer(per_project_scoped), unique_answer(per_project_strict)

def evaluate(seed, index):
    family, view, records, current = make_case(seed, index)
    gold = oracle(view, records, current)
    targets = (view.named_project,) if view.named_project else view.projects
    scoped, strict = evidence_decisions(view, targets)
    guesses = {"summary": summary_decision(view.request, targets, view.summary),
               "latest": latest_decision(view.request, view.history), "scoped": scoped,
               "owner_first": strict}
    return family, view, gold, guesses

def blank_group():
    return {"count": 0, "expected_ask": 0,
            "policies": {p: dict.fromkeys(("correct", "unnecessary_questions", "unsupported_actions",
                                           "source_correct", "source_eligible"), 0) for p in POLICIES},
            "paired": {f"{l}_vs_{r}": dict.fromkeys(("both_correct", "left_only", "right_only", "both_wrong"), 0)
                       for l, r in PAIRINGS}}

def update(group, gold, guesses):
    group["count"] += 1
    group["expected_ask"] += int(gold.action == ASK)
    correct = {}
    for p, guess in guesses.items():
        counts = group["policies"][p]
        correct[p] = guess.action == gold.action
        if correct[p]:
            counts["correct"] += 1
        elif guess.action == ASK:
            counts["unnecessary_questions"] += 1
        else:
            counts["unsupported_actions"] += 1
        if gold.action != ASK:
            counts["source_eligible"] += 1
            counts["source_correct"] += int(correct[p] and guess.sources == gold.sources)
    for left, right in PAIRINGS:
        cell = ("both_correct" if correct[right] else "left_only") if correct[left] else (
            "right_only" if correct[right] else "both_wrong")
        group["paired"][f"{left}_vs_{right}"][cell] += 1

def batch(seed, count):
    bounded(seed, MAX_SEED, "seed")
    bounded(count, MAX_COUNT, "count", 1)
    groups = {f: blank_group() for f in FAMILIES}
    total = blank_group()
    failures = {}
    for index in range(count):
        family, _, gold, guesses = evaluate(seed, index)
        update(groups[family], gold, guesses)
        update(total, gold, guesses)
        for policy, answer in guesses.items():
            if policy not in failures and answer.action != gold.action:
                failures[policy] = {"seed": seed, "index": index, "family": family, "expected": gold.action,
                                    "actual": answer.action, "expected_sources": gold.sources,
                                    "actual_sources": answer.sources}
    return {"seed": seed, "count": count, "totals": total["policies"], "expected_ask": total["expected_ask"],
            "by_family": groups, "paired": total["paired"], "first_failures": failures}

def replay(seed, index):
    family, view, gold, guesses = evaluate(seed, index)
    return {"seed": seed, "index": index, "family": family, "public": asdict(view), "expected": asdict(gold),
            "decisions": {p: asdict(a) for p, a in guesses.items()}}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--count", type=int)
    operation.add_argument("--case", type=int)
    args = parser.parse_args()
    result = batch(args.seed, args.count) if args.count is not None else replay(args.seed, args.case)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
