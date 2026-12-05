"""Seeded multi-ticket conversations. No dependency on Rumbo or external data."""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

STYLES = ("desk_note", "radio", "handover", "email")
FAMILIES = ("parallel_order", "successive_edits", "reported_instruction",
            "proposal_history", "delegation", "ungrounded_fields",
            "implicit_scope", "conditional_branch", "mixed_history", "withdrawal")
WORKERS = ("Amira", "Basil", "Cleo", "Dara", "Eli", "Faye", "Gus", "Hana", "Ivo",
           "Jori", "Kira", "Lev", "Mina", "Niko", "Orla", "Paz", "Rafi", "Tova")
SITES = ("Alder Shed", "Birch Gate", "Cedar Lock", "Dune Yard", "Elm Quay", "Fern Pier",
         "Grove Hall", "Heath Bay", "Iris Mill", "Juniper Dock", "Larch Port", "Reed Court")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
DIRECTORS = ("Rowan", "Sylvie", "Teo", "Uma", "Vivian", "Wes", "Xena", "Yves")
OPTIONS = ("Amber", "Beryl", "Coral", "Denim", "Ecru", "Flint")
FIELDS = ("worker", "site", "day")
# Each row contains two phrasings from each wording register, in STYLES order.
FORMS = {
    "commit": (
        ("I confirm the booking for {p}.", "Please record the final assignment as {p}."),
        ("Dispatch confirmed: {p}.", "Go ahead with {p}."),
        ("The arrangement I have signed off is {p}.", "I have settled on {p}."),
        ("My decision is to book {p}.", "Please treat {p} as approved.")),
    "amend": (
        ("Change only the listed part: {p}.", "Amend the existing booking to {p}."),
        ("Correction to the booking: {p}.", "Switch the indicated field to {p}."),
        ("Keep the rest as agreed and use {p}.", "One amendment to the arrangement: {p}."),
        ("Please revise this part of my booking to {p}.", "I am changing just this detail: {p}.")),
    "offer": (
        ("Option {o} would be {p}.", "I propose {p} under label {o}."),
        ("Suggestion {o}: {p}.", "Standby idea {o} is {p}."),
        ("Put {p} on the shortlist as {o}.", "I floated {o}, meaning {p}."),
        ("For consideration, option {o} pairs {p}.", "May I suggest {p} as option {o}?")),
    "adopt": (
        ("I approve option {o}.", "Book the proposal labeled {o}."),
        ("Go with option {o}.", "Green light for {o}."),
        ("I have chosen the alternative called {o}.", "My sign-off is for {o}."),
        ("Please take option {o} as my final choice.", "I accept the proposed option {o}.")),
    "clear": (
        ("Cancel the booking and its options.", "Withdraw the assignment and the proposals."),
        ("Stand down on the booking and options.", "Scratch the whole booking, options included."),
        ("I have withdrawn the arrangement and all alternatives.", "The booking and its shortlist are cancelled."),
        ("Please cancel this booking and its proposals.", "I am withdrawing the booking and all options.")),
    "handoff": (
        ("I transfer approval authority to {d}.", "Hand decision authority over to {d}."),
        ("Control passes to {d}.", "From here {d} has the final say."),
        ("I have handed the sign-off to {d}.", "The decision now belongs to {d}."),
        ("Please direct approvals to {d} from now on.", "I delegate final booking authority to {d}.")),
    "quote": (
        ("The old note said ‘I confirm {p}’.", "Quoting an earlier message: ‘Book {p}’."),
        ("Readback of yesterday's line: ‘Dispatch {p}’.", "Transcript only: ‘Go ahead with {p}’."),
        ("I copied the archived instruction, ‘Use {p}’.", "Earlier paperwork reads ‘I chose {p}’."),
        ("For reference, the old email said ‘Book {p}’.", "Here is the prior wording: ‘I approve {p}’.")),
    "condition": (
        ("If the permit clears, we could book {p}.", "Conditional on approval, use {p}."),
        ("If the road opens, dispatch {p}.", "On clearance only: {p}."),
        ("We would go with {p} provided the gate opens.", "The fallback if the first plan fails is {p}."),
        ("Should the permit arrive, please use {p}.", "If approval comes through, I would book {p}.")),
    "ask": (
        ("Can we confirm that it is {p}?", "Is the proposed booking {p}?"),
        ("Query: are we booking {p}?", "Have we cleared {p}?"),
        ("Did anyone agree to {p}?", "I wonder whether the choice was {p}?"),
        ("Could you let me know if we chose {p}?", "Would you confirm whether {p} was approved?")),
}

REVIEW = None


@dataclass(frozen=True)
class Event:
    operation: str
    ticket: str
    speaker: str
    payload: tuple
    option: str
    delegate: str
    implicit: bool


def make_case(seed):
    rng = random.Random(seed ^ 0x821B3820)
    family = FAMILIES[seed % len(FAMILIES)]
    style = (seed // len(FAMILIES)) % len(STYLES)
    tickets = tuple(f"JOB-{n}" for n in rng.sample(range(100, 990), 3))
    people = rng.sample(DIRECTORS, 4)
    owners = dict(zip(tickets, [people[0], people[1], rng.choice(people)]))
    local_workers, local_sites = rng.sample(WORKERS, 5), rng.sample(SITES, 4)
    local_days, local_options = rng.sample(DAYS, 4), rng.sample(OPTIONS, 3)
    target, other, third = tickets
    events = []
    spoken_scope = {}
    observed_owners = dict(owners)
    operations = tuple(FORMS)

    def emit(op, ticket=target, by=None, option=None, field=None, implicit=False, delegate=None):
        author = by or observed_owners[ticket]
        implicit = implicit and spoken_scope.get(author) == ticket
        vals = [rng.choice(local_workers), rng.choice(local_sites), rng.choice(local_days)]
        if op == "amend":
            changed = field if field is not None else rng.randrange(3)
            vals = [v if j == changed else None for j, v in enumerate(vals)]
        if op not in {"commit", "offer", "amend", "quote", "condition", "ask"}:
            vals = [None] * 3
        delegate = delegate or rng.choice([p for p in people if p != author])
        events.append(Event(op, ticket, author, tuple(vals), option or rng.choice(local_options), delegate, implicit))
        spoken_scope[author] = ticket
        if op == "handoff" and author == observed_owners[ticket]:
            observed_owners[ticket] = delegate

    def outsider(ticket=target):
        return rng.choice([p for p in people if p != observed_owners[ticket]])

    def fringe(ticket):
        for _ in range(rng.randrange(4)):
            emit(rng.choice(operations), ticket, by=rng.choice(people), implicit=bool(rng.randrange(2)))

    fringe(other)
    fringe(target)
    # Independent nuisance turns do not require target and distractor to differ in owner.
    if family == "parallel_order":
        emit(rng.choice(("commit", "clear", "offer")))
        for _ in range(rng.randint(1, 4)):
            emit(rng.choice(("commit", "offer", "amend")), rng.choice((other, third)))
    elif family == "successive_edits":
        emit(rng.choice(("commit", "commit", "clear")))
        for _ in range(rng.randint(1, 5)):
            emit("amend", implicit=bool(rng.randrange(2)))
    elif family == "reported_instruction":
        emit(rng.choice(("commit", "clear")))
        emit("quote", by=rng.choice((observed_owners[target], outsider())))
        if rng.randrange(2):
            emit("commit", by=outsider())
    elif family == "proposal_history":
        key = local_options[0]
        emit("offer", by=outsider(), option=key)
        emit("offer", by=outsider(), option=rng.choice((key, local_options[1])))
        emit("offer", other, option=key)
        if rng.randrange(3) == 0:
            emit("clear")
        emit("adopt", option=rng.choice((key, key, local_options[2])))
    elif family == "delegation":
        emit(rng.choice(("commit", "clear", "offer")))
        old = observed_owners[target]
        emit("handoff", delegate=outsider())
        if rng.randrange(2):
            emit(rng.choice(("commit", "clear", "amend")))
        emit(rng.choice(("commit", "clear", "handoff")), by=old)
    elif family == "ungrounded_fields":
        emit("clear")
        fields = [0, 1, 2]
        rng.shuffle(fields)
        for field in fields:
            emit("amend", field=field, implicit=bool(rng.randrange(2)))
        if rng.randrange(3) == 0:
            emit("commit")
    elif family == "implicit_scope":
        emit(rng.choice(("commit", "clear")))
        emit("offer", other, by=outsider())
        emit("amend", implicit=True)
        emit("offer", other, by=observed_owners[target])
        emit("amend", other, by=observed_owners[target], implicit=True)
    elif family == "conditional_branch":
        emit(rng.choice(("commit", "clear", "offer")))
        for _ in range(rng.randint(1, 3)):
            emit(rng.choice(("condition", "ask", "quote")), by=rng.choice(people))
    elif family == "mixed_history":
        for _ in range(rng.randint(4, 13)):
            t = rng.choice((target, target, other, third))
            emit(rng.choice(operations), t, by=rng.choice((observed_owners[t], rng.choice(people))),
                 implicit=bool(rng.randrange(2)))
    elif family == "withdrawal":
        emit("commit")
        emit("offer", by=outsider(), option=local_options[0])
        emit("clear")
        emit(rng.choice(("adopt", "amend", "commit", "condition")), option=local_options[0])
    # Append distracting notes for the parallel tickets.
    for _ in range(rng.randrange(4)):
        emit(rng.choice(("quote", "ask", "condition", "offer")), rng.choice((other, third)), by=rng.choice(people))
    turns = []
    for e in events:
        form = rng.choice(FORMS[e.operation][style])
        if all(e.payload):
            worker, site, day = e.payload
            payload = rng.choice((f"{worker} at {site} on {day}", f"{day} at {site} with {worker}",
                                  f"{site} on {day} with {worker}"))
        else:
            payload = next((v for v in e.payload if v), "")
        prefix = rng.choice(("For my last ticket", "On my preceding ticket")) if e.implicit else e.ticket
        turns.append((e.speaker, prefix + " — " + form.format(p=payload, o=e.option, d=e.delegate)))
    return {"ticket": target, "owners": owners, "turns": turns}, events, family, style


def gold(events, owners, target, omitted=None):
    """Interpret typed generator events without consulting rendered text or any predictor."""
    owner = owners[target]
    booking = None
    proposals = {}
    scope = {}
    for index, e in enumerate(events):
        if index == omitted:
            continue
        if not e.implicit:
            scope[e.speaker] = e.ticket
        if scope.get(e.speaker) != target:
            continue
        if e.operation == "offer":
            proposals[e.option] = e.payload
        elif e.speaker != owner:
            continue
        elif e.operation == "handoff":
            owner = e.delegate
        elif e.operation == "clear":
            booking = None
            proposals.clear()
        elif e.operation == "commit":
            booking = e.payload
        elif e.operation == "adopt":
            booking = proposals.get(e.option)
        elif e.operation == "amend" and booking is not None:
            booking = tuple(new or prior for new, prior in zip(e.payload, booking))
    return booking


VOCAB = (WORKERS, SITES, DAYS, OPTIONS, DIRECTORS)
SLOT_KIND = {v: i for i, group in enumerate(VOCAB) for v in group}
SLOT_RE = re.compile(r"\b(?:" + "|".join(re.escape(v) for v in sorted(SLOT_KIND, key=len, reverse=True)) + r")\b")
SLOT_NAMES = ("personslot", "siteslot", "dayslot", "optionslot", "directorslot")


def extract(content):
    slots = [None] * len(VOCAB)

    def mask(m):
        value = m.group()
        index = SLOT_KIND[value]
        slots[index] = value
        return SLOT_NAMES[index]
    return SLOT_RE.sub(mask, content).lower(), tuple(slots)


def features(signature):
    words = re.findall(r"[a-z]+|[?]", signature)
    counts = Counter("w/" + w for w in words)
    counts.update("b/" + a + "_" + b for a, b in zip(words, words[1:]))
    # Character substrings permit limited transfer between morphologically related cue words.
    for w in words:
        if w.endswith("slot"):
            continue
        counts.update("c/" + w[i:i+4] for i in range(len(w) - 3))
    return counts


@lru_cache(maxsize=8)
def fit(excluded):
    rows = []
    for op, registers in FORMS.items():
        for register, forms in enumerate(registers):
            if register == excluded:
                continue
            if op == "amend":
                payloads = (WORKERS[0], SITES[0], DAYS[0])
            else:
                payloads = (f"{WORKERS[0]} at {SITES[0]} on {DAYS[0]}",
                            f"{DAYS[0]} at {SITES[0]} with {WORKERS[0]}",
                            f"{SITES[0]} on {DAYS[0]} with {WORKERS[0]}")
            for form in forms:
                for p in payloads if "{p}" in form else ("",):
                    sig, _ = extract(form.format(p=p, o=OPTIONS[0], d=DIRECTORS[0]))
                    rows.append((op, features(sig)))
    df = Counter(feature for _, counts in rows for feature in counts)
    weights = {k: math.log((1 + len(rows)) / (1 + freq)) + 1 for k, freq in df.items()}
    prototypes = []
    for op, vector in rows:
        vector = {k: v * weights[k] for k, v in vector.items()}
        norm = math.sqrt(sum(v*v for v in vector.values()))
        prototypes.append((op, {k: v / norm for k, v in vector.items()}))
    return weights, prototypes


@lru_cache(maxsize=4096)
def classify(signature, excluded):
    weights, prototypes = fit(excluded)
    query = {k: v * weights[k] for k, v in features(signature).items() if k in weights}
    # Stable order of operations and training forms resolves ties.
    return max(prototypes, key=lambda row: sum(query.get(k, 0.) * v for k, v in row[1].items()))[0]


def parse_turns(case):
    result = []
    for speaker, utterance in case["turns"]:
        prefix, content = utterance.split(" — ", 1)
        ticket = prefix if prefix in case["owners"] else None
        signature, slots = extract(content)
        result.append((speaker, ticket, signature, slots))
    return result


def observations(parsed, omitted=None):
    # An erased explicit mention can change the referent of a later anaphor.
    last_ticket = {}
    result = []
    for i, (speaker, explicit, signature, slots) in enumerate(parsed):
        if i == omitted:
            continue
        if explicit:
            last_ticket[speaker] = explicit
        result.append((speaker, last_ticket.get(speaker), signature, slots))
    return result


def predictions(case, obs, excluded):
    target = case["ticket"]
    owner = case["owners"][target]
    options = {}
    latest = scoped = anchored = nearest = None
    loose_fields = [None] * 3
    acts = []
    for speaker, ticket, signature, slots in obs:
        act = classify(signature, excluded)
        acts.append(act)
        values = slots[:3]
        if all(values):
            latest = values
            if ticket == target:
                scoped = values
        if ticket != target:
            continue
        option, delegate = slots[3:]
        if act == "offer" and option and all(values):
            options[option] = values
        if speaker != owner:
            continue
        if act == "handoff" and delegate:
            owner = delegate
        elif act == "clear":
            options.clear()
            anchored = nearest = None
            loose_fields = [None] * 3
        elif act == "adopt" or (act == "commit" and all(values)):
            anchored = options.get(option) if act == "adopt" else values
            nearest = anchored
            loose_fields = list(anchored or (None,) * 3)
        elif act == "amend" and any(values):
            # Nearest relation can assert only the relation its latest turn actually supplied.
            nearest = values if all(values) else None
            loose_fields = [v or previous for v, previous in zip(values, loose_fields)]
            if anchored is not None:
                anchored = tuple(v or previous for v, previous in zip(values, anchored))
    return {"latest": latest, "scope_latest": scoped, "nearest_relation": nearest,
            "field_nearest": tuple(loose_fields) if all(loose_fields) else None,
            "anchored_replay": anchored}, acts


def outcome(expected, actual):
    if actual is None:
        return "correct_review" if expected is None else "needless_review"
    if actual == expected:
        return "correct_assert"
    return "unsupported_assert" if expected is None else "wrong_value"


def trial(seed):
    case, events, family, style = make_case(seed)
    expected = gold(events, case["owners"], case["ticket"])
    parsed = parse_turns(case)
    obs = observations(parsed)
    raw = {"seed": seed, "challenge": family, "register": STYLES[style], "case": case, "gold": expected}
    decisions = {}
    boundaries = {}
    for group, excluded in (("seen", -1), ("unseen", style)):
        preds, acts = predictions(case, obs, excluded)
        for model, actual in preds.items():
            if model in ("scope_latest", "latest"):
                key = model
            else:
                key = f"{group}/{model}"
            decisions[key] = actual
        boundaries[group] = [(event.operation, predicted) for event, predicted in zip(events, acts)]
    raw["decisions"] = decisions
    # Exhaustive single-turn deletion. Only the transfer arm is run on erasures.
    removals = []
    for index in range(len(parsed)):
        changed_gold = gold(events, case["owners"], case["ticket"], omitted=index)
        changed, _ = predictions(case, observations(parsed, omitted=index), style)
        removals.append({"turn": index, "gold": changed_gold,
                         "nearest_relation": changed["nearest_relation"],
                         "field_nearest": changed["field_nearest"],
                         "anchored_replay": changed["anchored_replay"]})
    raw["erasures"] = removals
    return raw, boundaries


def run_batch(start, count):
    digest = hashlib.sha256()
    counts = Counter()
    samples = []
    for seed in range(start, start + count):
        raw, boundaries = trial(seed)
        digest.update(json.dumps(raw, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode() + b"\n")
        if seed == start:
            samples.append(raw)
        family, style = raw["challenge"], raw["register"]
        expected = raw["gold"]
        scores = {k: outcome(expected, v) for k, v in raw["decisions"].items()}
        for model, label in scores.items():
            counts[f"overall/{model}/{label}"] += 1
            counts[f"family/{family}/{model}/{label}"] += 1
            counts[f"register/{style}/{model}/{label}"] += 1
        for scenario in ("seen", "unseen"):
            for op, guess in boundaries[scenario]:
                counts[f"act/{scenario}/{op}/{guess}"] += 1
            for baseline in ("nearest_relation", "field_nearest"):
                before = scores[f"{scenario}/{baseline}"]
                after = scores[f"{scenario}/anchored_replay"]
                counts[f"paired/{scenario}/{baseline}/{before}/{after}"] += 1
        for erased in raw["erasures"]:
            true_change = erased["gold"] != expected
            for model in ("nearest_relation", "field_nearest", "anchored_replay"):
                old = raw["decisions"][f"unseen/{model}"]
                new = erased[model]
                flip = "flip" if old != new else "stable"
                required = "gold_change" if true_change else "gold_stable"
                joint = "both_exact" if old == expected and new == erased["gold"] else "inexact"
                counts[f"erasure/{model}/{required}/{flip}/{joint}"] += 1
                counts[f"erased_outcome/{model}/{outcome(erased['gold'], new)}"] += 1
        counts[f"composition/{family}/{style}"] += 1
    return {"counts": dict(sorted(counts.items())), "digest": digest.hexdigest(), "sample": samples, "cases": count}
