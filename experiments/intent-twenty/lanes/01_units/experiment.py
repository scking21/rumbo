"""Compare two readers of attachment size limits. Public entry point: trial(seed)."""

import itertools
import random
import re
from decimal import Decimal


# Both readers receive only the desk card and the submitted manifest.
_QUANTITY = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*"
    r"(gibibytes?|mebibytes?|kibibytes?|gigabytes?|megabytes?|kilobytes?|"
    r"bytes?|[kmg]ib|[kmg]b|[kmg]|b)\b", re.I
)
_UNITS = {
    "b": (1,), "byte": (1,),
    "kb": (1000,), "kilobyte": (1000,), "kib": (1024,), "kibibyte": (1024,),
    "mb": (1000**2,), "megabyte": (1000**2,), "mib": (1024**2,), "mebibyte": (1024**2,),
    "gb": (1000**3,), "gigabyte": (1000**3,), "gib": (1024**3,), "gibibyte": (1024**3,),
    "k": (1000, 1024), "m": (1000**2, 1024**2), "g": (1000**3, 1024**3),
}
_EACH_BASIC = re.compile(r"\beach\b|\bper[ -]file\b|\bindividual\b|\bany one\b")
_SUM_BASIC = re.compile(r"\btotal\b|\bcombined\b|\bwhole\b|\baltogether\b")
_EACH_MORE = re.compile(r"\bevery\b|\bsingle\b|\bapiece\b|\bone attachment at a time\b")
_SUM_MORE = re.compile(r"\bacross\b|\bjointly\b|\bas a group\b|\badding up\b|\btaken together\b")
_STRICT_BASIC = re.compile(r"\bless than\b|\bunder\b|\bbelow\b|\bstrictly\b")
_STRICT_MORE = re.compile(r"\breach(?:es|ing)?\b|\bno room at exactly\b|\bequality triggers a hold\b")
_INCL = re.compile(
    r"\bat most\b|\bup to\b|\bno (?:more|larger) than\b|\bmay equal\b|"
    r"\bceiling\b|\bexceeds?\b|\bbeyond\b|\bthrough\b|\bmaximum\b|\bis fine\b"
)


def _reader_inputs(case):
    sizes = [item["bytes"] for item in case["manifest"]]
    return max(sizes), sum(sizes)


def _quantity(text):
    hit = _QUANTITY.search(text)
    if hit is None:
        return ()
    values = _UNITS[hit[2].lower().removesuffix("s")]
    return tuple(Decimal(hit[1]) * scale for scale in values)


def _decision(success):
    return "release" if success else "hold"


def baseline(case):
    """Phrase/field extraction with exact arithmetic and conservative ambiguity."""
    largest, total = _reader_inputs(case)
    uncertain = False
    for sentence in case["conditions"]:
        line = sentence.lower()
        limits = _quantity(line)
        each, combined = bool(_EACH_BASIC.search(line)), bool(_SUM_BASIC.search(line))
        if len(limits) != 1 or each == combined:
            uncertain = True
            continue
        actual = largest if each else total
        strict = bool(_STRICT_BASIC.search(line))
        if actual > limits[0] or (strict and actual == limits[0]):
            return "hold"
    return "clarify" if uncertain else "release"


def candidate(case):
    """Evaluate the conjunction under compatible readings before requesting a ruling."""
    largest, total = _reader_inputs(case)
    parsed = []
    for sentence in case["conditions"]:
        line = sentence.lower()
        limits = _quantity(line)
        if not limits:
            return "clarify"
        each = _EACH_BASIC.search(line) or _EACH_MORE.search(line)
        combined = _SUM_BASIC.search(line) or _SUM_MORE.search(line)
        if each and not combined:
            measures = (largest,)
        elif combined and not each:
            measures = (total,)
        else:
            measures = (largest, total)
        # A negative prohibition can contain a positive comparison ('may not exceed').
        if _STRICT_BASIC.search(line) or _STRICT_MORE.search(line):
            inclusions = (False,)
        elif _INCL.search(line):
            inclusions = (True,)
        else:
            inclusions = (False, True)
        parsed.append((measures, limits, inclusions))

    results = set()
    # Bare unit prefixes and inherited unqualified scopes have one meaning per card.
    # Unknown comparisons are local to their sentences. At most two per card.
    for scope, system in itertools.product(range(2), repeat=2):
        can_fail = False
        all_could_pass = True
        for measures, limits, inclusions in parsed:
            size = measures[scope % len(measures)]
            cap = limits[system % len(limits)]
            if size > cap or (size == cap and False in inclusions):
                can_fail = True
            if size > cap or (size == cap and True not in inclusions):
                all_could_pass = False
        if all_could_pass:
            results.add(True)
        if can_fail:
            results.add(False)
        if len(results) == 2:
            return "clarify"
    return _decision(results.pop())


# Generation and adjudication use integer quarters of *written* units. Neither
# gold nor the generators call the parsers or their normalization tables.
_FAMILIES = (
    "plain", "inclusive_edge", "strict_edge", "si_iec_gap", "joint_limits",
    "omitted_scope", "shorthand", "ambiguous_agreement", "heldout_wording", "joint_ambiguity",
)
_FMT = {
    "each": (
        "each attachment", "any one file", "each item",
    ),
    "sum": (
        "the whole submission", "the combined bundle", "the total transfer",
    ),
}
_CAPS = {
    True: (
        "Allow {subject} up to {q}.", "The maximum for {subject} is {q}.",
        "Keep {subject} at most {q}.", "Hold if {subject} exceeds {q}.",
    ),
    False: (
        "Keep {subject} strictly below {q}.", "Allow {subject} only under {q}.",
        "Require {subject} to be less than {q}.",
    ),
}
_UNSPECIFIED = {
    True: ("The recorded ceiling is {q}.", "Accept up to {q}."),
    False: ("Size must be below {q}.", "Accept only under {q}."),
}
# Separate from regular renderer. Contains negation, adverse-event triggers,
# uncommon comparison verbs and displaced scope. No examples are fitted.
_SHIFT = {
    ("each", True): (
        "For every attachment, {q} is fine, but anything beyond that is oversized.",
        "Per file, there is no requirement to stay below {q}; equality is acceptable.",
        "A single part may equal {q}.",
    ),
    ("each", False): (
        "Flag a single part the moment it reaches {q}.",
        "One attachment at a time, the desk needs a size shy of {q}.",
        "At {q} apiece, equality triggers a hold.",
    ),
    ("sum", True): (
        "The attachments taken together may equal {q}.",
        "There is room through {q} across all submitted files.",
        "Add the parts as a group; stop only beyond {q}.",
    ),
    ("sum", False): (
        "On adding up all attachments, hold on reaching {q}.",
        "When the parts jointly touch {q}, the transfer is already too large.",
        "For the total, equality triggers a hold at {q}.",
    ),
}
_LEVELS = {
    1: ("kB", "kilobytes", "KiB", "kibibytes", "K"),
    2: ("MB", "megabytes", "MiB", "mebibytes", "M"),
    3: ("GB", "gigabytes", "GiB", "gibibytes", "G"),
}


def _rule(rng, scope, inclusive, bare=False, allow_bytes=True):
    level = rng.randint(0 if allow_bytes and not bare else 1, 3)
    system = "unknown" if bare else rng.choice(("si", "iec"))
    quarters = rng.choice((1, 2, 3, 4)) + 4 * rng.randint(1, 31)
    if level == 0:
        quarters = 4 * rng.randint(16, 4500)
        system = "si"
    return (scope, inclusive, level, system, quarters)


def _cap(spec, unknown_system):
    _, _, level, system, quarters = spec
    base = 1024 if (unknown_system if system == "unknown" else system) == "iec" else 1000
    return quarters * base**level // 4


def _render(rng, spec, shifted=False):
    scope, inclusive, level, system, quarters = spec
    quotient, remainder = divmod(quarters, 4)
    amount = str(quotient) + ("", ".25", ".5", ".75")[remainder]
    if level == 0:
        unit = rng.choice(("B", "bytes"))
    elif system == "unknown":
        unit = _LEVELS[level][4]
    else:
        offset = 2 if system == "iec" else 0
        unit = _LEVELS[level][offset + rng.randrange(2)]
    q = amount + ("" if len(unit) <= 3 and rng.getrandbits(1) else " ") + unit
    if scope == "implicit":
        return rng.choice(_UNSPECIFIED[inclusive]).format(q=q)
    if shifted:
        return rng.choice(_SHIFT[scope, inclusive]).format(q=q)
    return rng.choice(_CAPS[inclusive]).format(subject=rng.choice(_FMT[scope]), q=q)


def _partition(rng, total, count):
    splits = sorted(rng.sample(range(1, total), count - 1))
    return [end - start for start, end in zip([0] + splits, splits + [total])]


def _oracle(sizes, rules):
    outcomes = set()
    for scope in ("each", "sum"):
        for system in ("si", "iec"):
            approved = True
            for spec in rules:
                nominal, inclusive, *_ = spec
                measure = scope if nominal == "implicit" else nominal
                actual = sum(sizes) if measure == "sum" else max(sizes)
                # Integer byte counts turn a strict limit into an inclusive one.
                approved &= actual <= _cap(spec, system) - int(not inclusive)
            outcomes.add(approved)
    if len(outcomes) == 1:
        return "release" if True in outcomes else "hold"
    return "clarify"


def _generate(seed):
    rng = random.Random(seed)
    family = _FAMILIES[seed % len(_FAMILIES)]
    named_scope = rng.choice(("each", "sum"))
    scope = "implicit" if family in ("omitted_scope", "ambiguous_agreement", "joint_ambiguity") else named_scope
    inc = bool(rng.getrandbits(1))
    if family in ("inclusive_edge", "strict_edge"):
        inc = family == "inclusive_edge"
    rule = _rule(rng, scope, inc, family == "shorthand", family != "si_iec_gap")
    rules = [rule]
    cap = _cap(rule, "si")
    count = rng.randint(2, 6)
    if family in ("shorthand", "si_iec_gap"):
        _, _, level, _, quarters = rule
        lo, hi = (quarters * base**level // 4 for base in (1000, 1024))
        target = rng.choice((lo, hi, rng.randint(lo + 1, hi - 1))) if hi - lo > 1 else lo
        if family == "shorthand" and rng.randrange(4) == 0:
            target = rng.choice((lo - 1, hi + 1))
    elif family in ("inclusive_edge", "strict_edge", "heldout_wording"):
        target = cap
    else:
        delta = rng.choice((-1, 0, 1, -cap // 3, cap // 2))
        target = max(count, cap + delta)
    if family in ("omitted_scope", "joint_ambiguity"):
        sizes = [cap - rng.randint(1, max(1, cap // 4)) for _ in range(count)]
    elif family == "ambiguous_agreement":
        sizes = (_partition(rng, max(count, cap - 1), count) if rng.getrandbits(1)
                 else [cap + 1] + [rng.randint(1, cap) for _ in range(count - 1)])
    elif named_scope == "each":
        sizes = [target] + [rng.randint(1, target) for _ in range(count - 1)]
    else:
        sizes = _partition(rng, target, count)
    if family in ("joint_limits", "joint_ambiguity"):
        bound_to_total = named_scope == "each"
        actual = sum(sizes) if bound_to_total else max(sizes)
        threshold = max(1, actual + rng.choice((-1, 0, 1)))
        rules.append(("sum" if bound_to_total else "each", bool(rng.getrandbits(1)), 0, "si", threshold * 4))
        rng.shuffle(rules)
    conditions = [_render(rng, spec, family == "heldout_wording") for spec in rules]
    rng.shuffle(sizes)
    items = ["notes.txt", "chart.png", "forms.pdf", "figures.csv", "draft.odt", "summary.md"]
    names = rng.sample(items, count)
    case = {
        "desk_card": "All conditions apply. Bare K/M/G could use decimal or binary units. An unspecified scope could be per attachment or per submission. Release or hold if all readings agree; otherwise clarify.",
        "conditions": conditions,
        "manifest": [{"name": name, "bytes": size} for name, size in zip(names, sizes)],
    }
    return family, case, _oracle(sizes, rules)


def trial(seed: int) -> dict:
    family, case, gold = _generate(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
