"""One-statement close. Gold uses Decimal, readers use fixed-point integers."""
import random
import re
from decimal import Decimal, ROUND_HALF_EVEN, ROUND_HALF_UP


DISPLAY, EACH, TOTAL, PRINT_SUM = "display", "each", "total", "sum_printed"
MODES = (DISPLAY, EACH, TOTAL, PRINT_SUM)

# Request writers. Slots use the requested precision and real statement vocabulary.
DIRECT = {
    DISPLAY: (
        "Set the print format to {p} only. Leave both the ledger and posted total alone.",
        "Show {p} on the statement. All stored amounts should stay exactly as entered.",
    ),
    EACH: (
        "Replace each ledger amount with its value at {p}, then add those entries.",
        "Round every booked line to {p} before you add them up. Save the revised line amounts.",
    ),
    TOTAL: (
        "Keep the entries at full precision. Add them first and round the posted total to {p}.",
        "Round the grand total once, to {p}, after adding the original ledger entries.",
    ),
    PRINT_SUM: (
        "Preserve the ledger. For the posted total, add up the line amounts as printed at {p}.",
        "Use {p}. The posted total must equal the sum of the visible lines. Keep the originals.",
    ),
}
ORDINARY = {
    DISPLAY: (
        "Give the customer a copy at {p}. It's a cosmetic change, including the bottom line.",
        "The statement should read at {p}. The books already balance. Please just change how it looks.",
    ),
    EACH: (
        "Take each entry down to {p} in the books. The bottom line is whatever those new entries add up to.",
        "For this close, book every line at {p}. Add what's actually booked.",
    ),
    TOTAL: (
        "Do the addition with everything we've got. Only the final figure we book should land at {p}.",
        "I need {p}. Carry all the little bits through the addition and trim the figure we post at the end.",
    ),
    PRINT_SUM: (
        "File the detail as it came in. The amount we post at the bottom has to match what a customer adds up from the paper copy at {p}.",
        "Use {p} for the statement. Keep the original detail in the books, but post what you'd get by adding the printed figures.",
    ),
}
SHIFT = {
    DISPLAY: (
        "Change the ink, leave the arithmetic. Let's use {p}.",
        "The paper can forget a digit. The books can't. Set it to {p}.",
    ),
    EACH: (
        "Get every posting onto the {p} grid before you run the tape.",
        "Take the spare change out at the source, entry by entry. Use {p}, then total the survivors.",
    ),
    TOTAL: (
        "Bring all the crumbs to the end of the tape and tidy that one booking to {p}.",
        "Don't shave it on the way in. Give the last number a haircut to {p} when you book it.",
    ),
    PRINT_SUM: (
        "The customer's pocket calculator is the authority for what we book downstairs. Let the archive keep its extra digits. Print at {p}.",
        "Let the paper do the adding at {p}. Keep every source digit for the auditors.",
    ),
}
VAGUE = (
    "Get this statement to {p} for the close.",
    "Finance would like these amounts at {p} before lunch.",
    "Please take this sheet to {p} and use our standing procedure, if we have one.",
)
PARTIAL = (
    "Take the statement to {p}. Keep the original line entries. I don't have more detail.",
    "We need {p} with the source lines left intact. That's the whole note I received.",
)
HISTORY = (
    'Last close the note said, "{old}" That was last close. This time, {new}',
    'An older ticket asked, "{old}" For this statement, {new}',
    'Ignore this draft: "{old}" The signed request says, "{new}"',
)
PROCEDURES = {
    None: ("No standing procedure has been chosen.", "Ask the owner when the handling matters."),
    DISPLAY: ("Printing precision alone changes.", "Keep all stored figures as supplied."),
    EACH: ("Rewrite individual ledger entries at the selected precision before summing.",),
    TOTAL: ("Keep ledger detail intact and round the aggregate once for posting.",),
    PRINT_SUM: ("Keep the detail and post the sum of individually printed amounts.",),
}
PRECISIONS = (
    ("whole units", "zero decimal places", "the nearest whole unit"),
    ("one decimal place", "tenths", "1 place after the decimal"),
    ("two decimal places", "hundredths", "2 places after the decimal"),
    ("three decimal places", "thousandths", "3 places after the decimal"),
)
PROFILES = (
    ("Freight reconciliation", "USD", ("Line haul", "Fuel surcharge", "Handling", "Rebate", "Dock time", "Pickup", "Insurance")),
    ("Meter settlement", "kWh", ("North meter", "Roof array", "Storage", "Correction", "South meter", "Annex", "Pump")),
    ("Time settlement", "h", ("Workshop", "Travel", "Editing", "Callout", "Review", "Credit", "Consultation")),
    ("Consignment close", "EUR", ("Ceramics", "Prints", "Commission", "Glassware", "Return", "Framing", "Freight")),
)
FAMILIES = ("direct", "ordinary", "superseded", "vague", "no_difference", "preserve_detail", "idiomatic")


def decimal_result(case, places, method):
    """Independent accounting specification. None means no edits pending clarification."""
    rule = ROUND_HALF_EVEN if case["tie_rule"] == "half to even" else ROUND_HALF_UP
    amounts = [Decimal(row[1]) for row in case["lines"]]
    quantum = Decimal(1).scaleb(-places)
    rounded = [a.quantize(quantum, rounding=rule) for a in amounts]
    ledger = rounded if method == EACH else amounts
    total = sum(ledger)
    if method == TOTAL:
        total = total.quantize(quantum, rounding=rule)
    if method == PRINT_SUM:
        total = sum(rounded)
    show = places if method else case["current_print_places"]

    def print_value(number):
        number = number.quantize(Decimal(1).scaleb(-show), rounding=rule)
        return format(number if number else abs(number), f".{show}f")

    return {
        "action": "apply" if method else "clarify",
        "stored_lines": [format(n if n else abs(n), ".4f") for n in ledger],
        "posted_total": format(total if total else abs(total), ".4f"),
        "printed_lines": [print_value(n) for n in ledger],
        "printed_total": print_value(total),
    }


def make_case(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    places = rng.choices(range(4), (1, 2, 5, 2))[0]
    grid = 10 ** (4 - places)
    chosen = rng.choice(MODES)
    default = rng.choices((None,) + MODES, (5, 2, 2, 2, 2))[0]
    book, unit, titles = rng.choice(PROFILES)
    n = rng.randrange(3, 8)
    rows = []
    residues = [0, grid // 2, grid // 2 - 1, grid // 2 + 1, grid - 1]
    for name in rng.sample(titles, n):
        integral = rng.randrange(0, 3001) * grid
        residue = 0 if family == "no_difference" else rng.choice(residues + [rng.randrange(grid)])
        sign = -1 if (name in ("Credit", "Return", "Rebate") or rng.random() < .17) else 1
        value = (integral + residue) * sign
        rows.append([name, f"{'-' if value < 0 else ''}{abs(value) // 10000}.{abs(value) % 10000:04}"])

    precision = rng.choice(PRECISIONS[places])
    possible = (chosen,)
    if family in ("vague", "no_difference", "preserve_detail"):
        partial = family == "preserve_detail"
        possible = (DISPLAY, TOTAL, PRINT_SUM) if partial else MODES
        request = rng.choice(PARTIAL if partial else VAGUE).format(p=precision)
    elif family == "superseded":
        old = rng.choice([m for m in MODES if m != chosen])
        obsolete = rng.choice(DIRECT[old]).format(p=rng.choice(PRECISIONS[(places + rng.randrange(1, 4)) % 4]))
        current = rng.choice(ORDINARY[chosen]).format(p=precision)
        request = rng.choice(HISTORY).format(old=obsolete, new=current)
    else:
        library = {"direct": DIRECT, "ordinary": ORDINARY, "idiomatic": SHIFT}[family]
        request = rng.choice(library[chosen]).format(p=precision)

    case = {
        "statement": book,
        "close_policy": (
            "This is a one-time statement. The current posted total is the exact sum of the lines. "
            "All printed figures use the same places. Use explicit instructions first, then a compatible "
            "standing procedure. If unresolved choices change the printed or stored amounts, ask before editing."
        ),
        "unit": unit,
        "current_print_places": rng.choice([p for p in range(5) if p != places]),
        "tie_rule": rng.choice(("half to even", "half away from zero")),
        "lines": rows,
        "standing_procedure": rng.choice(PROCEDURES[default]),
        "instructions": request,
    }
    if len(possible) == 1:
        gold = decimal_result(case, places, chosen)
    elif default in possible:
        gold = decimal_result(case, places, default)
    else:
        alternatives = [decimal_result(case, places, m) for m in possible]
        gold = alternatives[0] if all(a == alternatives[0] for a in alternatives) else decimal_result(case, places, None)
    return case, family, gold


def as_scaled(value):
    whole, frac = value.lstrip("-").split(".")
    unsigned = int(whole) * 10000 + int(frac.ljust(4, "0"))
    return -unsigned if value.startswith("-") else unsigned


def rounded_scaled(value, places, ties_even):
    step = 10 ** (4 - places)
    q, rem = divmod(abs(value), step)
    if rem * 2 > step or (rem * 2 == step and (not ties_even or q % 2 == 1)):
        q += 1
    return (-1 if value < 0 else 1) * q * step


def fixed_text(value, places):
    whole, remainder = divmod(abs(value), 10000)
    prefix = "-" if value < 0 else ""
    suffix = "." + f"{remainder:04}"[:places] if places else ""
    return f"{prefix}{whole}{suffix}"


def execute(case, places, mode):
    original = [as_scaled(row[1]) for row in case["lines"]]
    ties_even = case["tie_rule"] == "half to even"
    rounded = [rounded_scaled(n, places, ties_even) for n in original]
    stored = rounded if mode == EACH else original
    total = sum(stored)
    if mode == TOTAL:
        total = rounded_scaled(total, places, ties_even)
    elif mode == PRINT_SUM:
        total = sum(rounded)
    display = places if mode else case["current_print_places"]

    def render(n):
        return fixed_text(rounded_scaled(n, display, ties_even), display)

    return {
        "action": "apply" if mode else "clarify",
        "stored_lines": [fixed_text(n, 4) for n in stored],
        "posted_total": fixed_text(total, 4),
        "printed_lines": [render(n) for n in stored],
        "printed_total": render(total),
    }


PLACES = re.compile(r"\b(whole|zero|one|two|three|[0-3]|tenths|hundredths|thousandths)\b(?:\s+(?:decimal\s+)?places?|\s+units?)?", re.I)
WORDS = {"whole": 0, "zero": 0, "one": 1, "two": 2, "three": 3, "tenths": 1, "hundredths": 2, "thousandths": 3}


def precision_in(text):
    # Standalone 'one' can refer to the bottom booking, not to decimal places.
    matches = []
    for match in PLACES.finditer(text):
        word = match[1]
        if word in ("one", "two", "three", "zero") and "place" not in match[0]:
            continue
        if word == "whole" and "unit" not in match[0]:
            continue
        matches.append(match)
    if not matches:
        return None
    word = matches[-1][1]
    return int(word) if word.isdigit() else WORDS[word]


def default_in(case):
    note = case["standing_procedure"].lower()
    if "individually printed" in note:
        return PRINT_SUM
    if "aggregate" in note:
        return TOTAL
    if "rewrite" in note:
        return EACH
    if "printing precision" in note or "as supplied" in note:
        return DISPLAY
    return None


def baseline(case):
    """Conventional lexical command router. Last precision wins. Saved procedure breaks ambiguity."""
    text = case["instructions"].lower()
    places = precision_in(text)
    if places is None:
        return execute(case, case["current_print_places"], None)
    if re.search(r"sum of the visible|as printed|adding the printed|customer adds up", text):
        mode = PRINT_SUM
    elif re.search(r"replace each|round every|book every|each entry down", text):
        mode = EACH
    elif re.search(r"round the (posted|grand) total|final figure we book|figure we post at the end", text):
        mode = TOTAL
    elif re.search(r"print format|stored amounts should stay|cosmetic|how it looks", text):
        mode = DISPLAY
    else:
        mode = default_in(case)
        if mode == EACH and re.search("original line entries|source lines left intact", text):
            mode = None
        if mode is None:
            # If each source value is already on-grid, all supported alternatives coincide.
            if all(as_scaled(v) % (10 ** (4 - places)) == 0 for _, v in case["lines"]):
                mode = DISPLAY
    return execute(case, places, mode)


def resolve_underdetermined(case, places, allow_each):
    options = MODES if allow_each else (DISPLAY, TOTAL, PRINT_SUM)
    saved = default_in(case)
    if saved in options:
        return execute(case, places, saved)
    predictions = [execute(case, places, option) for option in options]
    if all(p == predictions[0] for p in predictions):
        return predictions[0]
    return execute(case, places, None)


def candidate(case):
    """Scope the live instruction, distinguish operands and commit points, reconcile public defaults."""
    text = case["instructions"].lower()
    text = re.split(r"that was last close\. this time,|for this statement,|the signed request says,", text)[-1]
    places = precision_in(text)
    if places is None:
        return execute(case, case["current_print_places"], None)
    paper_sum = re.search(r"(sum|add\w*)\b.{0,50}\b(visible|printed|paper copy)\b|pocket calculator|paper do the adding", text)
    each_commit = re.search(r"replace each ledger|round every booked|each entry down|book every line|every posting onto|at the source, entry by entry", text)
    final_commit = re.search(r"round the (posted|grand) total|only the final figure|through the addition.{0,55}post at the end|crumbs to the end", text)
    appearance = re.search(r"print format.{0,55}only|all stored amounts should stay|cosmetic change|just change how it looks|change the ink|paper can forget", text)
    if paper_sum:
        return execute(case, places, PRINT_SUM)
    if each_commit:
        return execute(case, places, EACH)
    if final_commit:
        return execute(case, places, TOTAL)
    if appearance:
        return execute(case, places, DISPLAY)
    keep = re.search(r"keep the original line entries|source lines left intact", text)
    return resolve_underdetermined(case, places, not keep)


def trial(seed: int) -> dict:
    case, family, gold = make_case(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case), "candidate": candidate(case), "slice": family}
