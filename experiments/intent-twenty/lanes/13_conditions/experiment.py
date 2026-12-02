"""Open-world conditional permission in short, user-supplied rules."""
import itertools
import random
import re


DOMAINS = (
    (("use the side entrance", "sign in at reception", "take the courtyard route"),
     ("the desk is staffed", "the courtyard is open", "the host is present", "the pass is valid",
      "the lift is working", "the group has a booking", "the lobby is open")),
    (("reserve a booth", "use the studio", "book the meeting room"),
     ("the calendar is current", "the host is available", "the booking is confirmed",
      "the caretaker is present", "the equipment is ready", "the office is open", "the session is private")),
    (("collect the parcel", "use the locker", "arrange a pickup"),
     ("the depot is open", "the label is legible", "the code is valid", "the parcel is ready",
      "the courier is present", "the order is paid", "the address is verified")),
    (("print the brochure", "post the flyer", "publish the notice"),
     ("the proof is approved", "the author has signed", "the date is final", "the image is licensed",
      "the text is final", "the venue is confirmed", "the editor is available")),
)
INSTRUCTION = (
    "Which listed choice do my rules confirm I may use? Choose the first confirmed one. "
    "Read each statement literally. A permission or restriction can leave other situations open. "
    "If every listed choice is ruled out, answer no. Otherwise, if knowing a missing fact could "
    "change a choice's status, ask about the first such statement in checklist order. "
    "If the rules leave the question open even with the relevant facts, say so."
)
FAMILIES = ("single_control", "direction", "exception", "compound_complete", "partial_compound",
            "missing", "alternative", "fronted", "two_sentence")
RELATIONS = ("sufficient", "necessary", "equivalent", "ban_unless", "allow_unless", "ban_if")


def describe_rule(rule, choice, rng, fronted, two_sentence):
    relation, join, facts = rule
    if two_sentence:
        intro = f"Consider whether {facts[0]} and whether {facts[1]}."
        quantifier = "either" if join == "or" else "both"
        ending = "answer is yes" if join == "or" else "answers are yes"
        return f"{intro} If {quantifier} {ending}, you may {choice}."
    condition = facts[0]
    if len(facts) == 2:
        prefix = ("both " if join == "and" else "either ") if rng.randrange(2) else ""
        condition = prefix + (" " + join + " ").join(facts)
    variants = {
        "sufficient": (f"You may {choice} if {condition}.", f"If {condition}, you may {choice}."),
        "necessary": (f"You may {choice} only if {condition}.", f"Only if {condition} may you {choice}."),
        "equivalent": (f"You may {choice} if and only if {condition}.",
                       f"You may {choice} exactly when {condition}."),
        "ban_unless": (f"Do not {choice} unless {condition}.", f"Unless {condition}, do not {choice}."),
        "allow_unless": (f"You may {choice} unless {condition}.", f"Unless {condition}, you may {choice}."),
        "ban_if": (f"You must not {choice} if {condition}.", f"If {condition}, you must not {choice}."),
    }
    return variants[relation][fronted]


def generate(seed):
    rng = random.Random(seed)
    choices, vocabulary = rng.choice(DOMAINS)
    family = rng.choice(FAMILIES)
    choices = rng.sample(choices, len(choices))
    requested = choices[:2] if family == "alternative" or (family != "single_control" and rng.randrange(3) == 0) else choices[:1]
    checklist = rng.sample(vocabulary, rng.randint(5, len(vocabulary)))
    facts = {name: rng.choice((False, True, None)) for name in checklist}
    rules = {}
    sentences = []
    for index, choice in enumerate(choices[:len(requested) + rng.randrange(2)]):
        relation = rng.choice(RELATIONS)
        size = rng.choice((1, 2))
        if index == 0:
            if family == "single_control":
                relation, size = "equivalent", 1
            elif family == "direction":
                relation, size = rng.choice(("sufficient", "necessary")), 1
            elif family == "exception":
                relation = rng.choice(("allow_unless", "ban_unless"))
            elif family in ("compound_complete", "partial_compound", "two_sentence"):
                size = 2
            if family == "two_sentence":
                relation = "sufficient"
        join = rng.choice(("and", "or")) if size == 2 else "atom"
        atoms = tuple(rng.sample(checklist, size))
        rules[choice] = (relation, join, atoms)
        if index == 0:
            if family in ("compound_complete", "single_control", "direction"):
                for atom in atoms:
                    facts[atom] = rng.choice((False, True))
            elif family == "partial_compound":
                facts[atoms[0]], facts[atoms[1]] = None, rng.choice((False, True))
            elif family == "missing":
                facts[atoms[0]] = None
        fronted = int(family == "fronted" or rng.randrange(3) == 0)
        sentences.append(describe_rule(rules[choice], choice, rng, fronted, family == "two_sentence" and index == 0))
    rng.shuffle(sentences)
    terms = {True: "yes", False: "no", None: "unknown"}
    public = {"request": INSTRUCTION, "choices": requested, "rules": sentences,
              "checklist": [{"statement": item, "answer": terms[facts[item]]} for item in checklist]}
    return public, rules, facts, family


# Each ordered pair is (condition, permission). A model is allowed to leave permission
# unspecified by admitting both of its values for the same condition.
MODELS = {
    "sufficient": {(False, False), (False, True), (True, True)},
    "necessary": {(False, False), (True, False), (True, True)},
    "equivalent": {(False, False), (True, True)},
    "ban_unless": {(False, False), (True, False), (True, True)},
    "allow_unless": {(False, True), (True, False), (True, True)},
    "ban_if": {(False, False), (False, True), (True, False)},
}


def oracle(choices, rules, facts):
    blocked = 0
    relevant = set()
    for choice in choices:
        relation, join, atoms = rules[choice]
        unknown = [atom for atom in atoms if facts[atom] is None]
        completions = {}
        for bits in itertools.product((False, True), repeat=len(unknown)):
            substitutions = dict(zip(unknown, bits))
            values = [substitutions.get(atom, facts[atom]) for atom in atoms]
            guard = any(values) if join == "or" else all(values)
            completions[bits] = frozenset(
                permit for permit in (False, True) if (guard, permit) in MODELS[relation])
        admissible = frozenset.union(*completions.values())
        if admissible == {True}:
            return {"answer": "yes", "choice": choice}
        if admissible == {False}:
            blocked += 1
        for i, atom in enumerate(unknown):
            for bits, outcome in completions.items():
                other = bits[:i] + (not bits[i],) + bits[i + 1:]
                if outcome != completions[other]:
                    relevant.add(atom)
                    break
    if blocked == len(choices):
        return {"answer": "no"}
    for atom in facts:
        if atom in relevant:
            return {"answer": "ask", "statement": atom}
    return {"answer": "open"}


def read_guard(phrase, facts):
    phrase = re.sub(r"^(either|both) ", "", phrase)
    if phrase in facts:
        return "atom", [phrase]
    for join in ("or", "and"):
        parts = phrase.split(f" {join} ")
        if len(parts) > 1 and all(part in facts for part in parts):
            return join, parts
    return None


def read_clause(sentence, choice, facts):
    sentence = sentence.lower().removesuffix(".")
    # Decode the permissions when the guard is false and true respectively.
    positive = ("open", "yes")
    required = ("no", "open")
    exact = ("no", "yes")
    negative = ("open", "no")
    exception = ("yes", "open")
    patterns = [
        (f"you may {choice} if and only if ", exact),
        (f"you may {choice} exactly when ", exact),
        (f"you may {choice} only if ", required),
        (f"you may {choice} if ", positive),
        (f"you may {choice} unless ", exception),
        (f"do not {choice} unless ", required),
        (f"you must not {choice} if ", negative),
    ]
    for prefix, outcomes in patterns:
        if sentence.startswith(prefix):
            guard = read_guard(sentence[len(prefix):], facts)
            if guard:
                return *guard, outcomes
    for prefix, suffix, outcomes in (
        ("if ", f", you may {choice}", positive),
        ("only if ", f" may you {choice}", required),
        ("if ", f", you must not {choice}", negative),
        ("unless ", f", you may {choice}", exception),
        ("unless ", f", do not {choice}", required),
    ):
        if sentence.startswith(prefix) and sentence.endswith(suffix):
            guard = read_guard(sentence[len(prefix):-len(suffix)], facts)
            if guard:
                return *guard, outcomes
    return None


def strict_guard(join, values):
    # Conservative checklist reader: defer evaluation until all inputs are available.
    if None in values:
        return None
    return any(values) if join == "or" else all(values)


def partial_guard(join, values):
    if join == "or" and True in values:
        return True
    if join == "and" and False in values:
        return False
    return strict_guard(join, values)


def interpret(case, evaluate):
    truth = {"yes": True, "no": False, "unknown": None}
    facts = {entry["statement"]: truth[entry["answer"]] for entry in case["checklist"]}
    missing = set()
    decisions = []
    for choice in case["choices"]:
        status = "open"
        for sentence in case["rules"]:
            clause = read_clause(sentence, choice, facts)
            if clause:
                join, atoms, outcomes = clause
                guard = evaluate(join, [facts[name] for name in atoms])
                if guard is None:
                    missing.update(name for name in atoms if facts[name] is None)
                else:
                    status = outcomes[guard]
                break
        if status == "yes":
            return {"answer": "yes", "choice": choice}
        decisions.append(status)
    if all(status == "no" for status in decisions):
        return {"answer": "no"}
    for name in facts:
        if name in missing:
            return {"answer": "ask", "statement": name}
    return {"answer": "open"}


def baseline(case):
    return interpret(case, strict_guard)


def candidate(case):
    return interpret(case, partial_guard)


def trial(seed: int) -> dict:
    case, rules, facts, family = generate(seed)
    return {"case": case, "gold": oracle(case["choices"], rules, facts), "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
