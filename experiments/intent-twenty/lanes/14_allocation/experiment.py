"""Interpret a release instruction and allocate whole pieces to receiving groups."""
import itertools
import random
import re
from fractions import Fraction


BASES = ("groups", "people", "requests")
ORDERS = ("waiting", "rotation")
FAMILIES = ("direct", "correction", "open_basis", "open_tiebreak", "zero_stock",
            "small_caps", "convergent", "partial_basis", "field_language")
BOARD_RULES = (
    "Plan today's release of whole pieces. Subtract protected stock from on-hand pieces. "
    "Deliveries due later cannot ship today. Fill as much as possible. No group can take more "
    "than either its request tally or its receiving limit. Split proportionally to the chosen "
    "weights, redistributing over-limit shares among the uncapped groups with the same weights. "
    "Round down, then give pieces to the largest fractional remainders. A priority order breaks "
    "ties only. Use a compatible standing choice for an unspecified instruction. With no priority, "
    "any tie order is allowed. Ask only if compatible instructions yield different shipments."
)
SITES = (
    ("youth center", "sketchbooks", ("Studio", "Workshop", "Loft", "Gallery", "Print room", "Annex")),
    ("branch library", "reading kits", ("Greenway", "Old Mill", "Station", "West End", "Market", "Heights")),
    ("community garden", "planters", ("Orchard", "Cedar", "Meadow", "Canal", "Summit", "Hilltop")),
    ("learning lab", "headsets", ("Alder", "Birch", "Maple", "Aspen", "Willow", "Spruce")),
)
DIRECT = {
    "groups": ("Give each group equal weight.", "Split evenly between sites."),
    "people": ("Scale the shares by headcount.", "Divide per participant."),
    "requests": ("Weight by the number of pieces requested.", "Allocate in proportion to request totals."),
}
FIELD = {
    "groups": ("A small branch gets the same starting share as a large one.",
               "One voice per branch when carving this up."),
    "people": ("Have each occupied chair count once towards the share.",
               "If two people turn up there, the site counts twice."),
    "requests": ("Let each tick on the order sheet count once.",
                 "The stacks of requisition slips set the proportions."),
}
OPEN = ("Find a fair split.", "Distribute the pieces equitably.", "Plan an equitable release.")
PARTIAL = ("Either the number of people or the order totals may set the shares.",
           "Both headcount and the requested quantities are acceptable bases.")
TIE_TEXT = {
    "waiting": ("Give tied extras to the longest-waiting first.", "For identical remainders, use waiting time."),
    "rotation": ("Give tied extras in rotation order.", "For identical remainders, use the service rotation."),
}
TIE_OPEN = ("", "There is no special instruction about leftovers.")


def specification(case, allowed, order):
    """Gold. Find the capped rational entitlement by sweeping capacity/weight breakpoints.

    At the rounding threshold enumerate every subset that can win a tied extra.
    """
    rows = case["groups"]
    stock = case["on_hand"] - case["protected"]
    limits = [min(row["requested"], row["receiving_limit"]) for row in rows]
    pieces = min(stock, sum(limits))
    choices = set()
    for basis in allowed:
        weights = [1 if basis == "groups" else row["participants" if basis == "people" else "requested"]
                   for row in rows]
        thresholds = sorted({Fraction(cap, w) for cap, w in zip(limits, weights) if w})
        quotas = [Fraction(0)] * len(rows)
        for endpoint in thresholds:
            at_endpoint = [min(Fraction(cap), endpoint * w) for cap, w in zip(limits, weights)]
            if sum(at_endpoint) < pieces:
                continue
            active = [i for i, (cap, w) in enumerate(zip(limits, weights)) if w and cap >= endpoint * w]
            frozen = sum(cap for i, cap in enumerate(limits) if i not in active)
            level = Fraction(pieces - frozen, sum(weights[i] for i in active))
            quotas = [min(Fraction(cap), level * w) for cap, w in zip(limits, weights)]
            break
        floors = [q.numerator // q.denominator for q in quotas]
        extras = pieces - sum(floors)
        if not extras:
            choices.add(tuple(floors))
            continue
        residues = [q - floor for q, floor in zip(quotas, floors)]
        cutoff = sorted(residues, reverse=True)[extras - 1]
        definite = {i for i, r in enumerate(residues) if r > cutoff}
        tied = [i for i, r in enumerate(residues) if r == cutoff]
        remaining = extras - len(definite)
        if order:
            field = "waiting_days" if order == "waiting" else "rotation_rank"
            tied.sort(key=lambda i: rows[i][field], reverse=(order == "waiting"))
            winners = [tied[:remaining]]
        else:
            winners = itertools.combinations(tied, remaining)
        for subset in winners:
            take = definite | set(subset)
            choices.add(tuple(floor + (i in take) for i, floor in enumerate(floors)))
    if len(choices) > 1:
        return {"action": "clarify"}
    plan, = choices
    return {"action": "release", "shipment": {r["site"]: x for r, x in zip(rows, plan)},
            "left_available": stock - sum(plan)}


def make_case(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    setting, material, names = rng.choice(SITES)
    n = rng.randint(2, 5)
    waiting = rng.sample(range(1, 36), n)
    rotation = rng.sample(range(1, n + 1), n)
    rows = [{"site": name, "participants": rng.randint(1, 14), "requested": rng.randint(0, 17),
             "receiving_limit": rng.randint(1, 13), "waiting_days": waiting[i], "rotation_rank": rotation[i]}
            for i, name in enumerate(rng.sample(names, n))]
    stock = rng.randint(1, 22)
    basis = rng.choice(BASES)
    order = rng.choice((None, None) + ORDERS)
    standing_basis = rng.choice((None, None) + BASES)
    standing_order = rng.choice((None, None) + ORDERS)
    allowed = (basis,)
    instruction = rng.choice(DIRECT[basis])
    if family == "field_language":
        instruction = rng.choice(FIELD[basis])
    elif family == "correction":
        old = rng.choice([b for b in BASES if b != basis])
        instruction = f"Previous proposal: {rng.choice(DIRECT[old])} Correction for today: {instruction}"
    elif family in ("open_basis", "convergent", "zero_stock"):
        allowed = BASES
        instruction = rng.choice(OPEN)
        if family == "open_basis" and rng.random() < .65:
            standing_basis = None
        if family == "convergent":
            # Ratios coincide despite missing instructions. Keep caps and stocks variable.
            people, requests = rng.randint(2, 12), rng.randint(4, 16)
            for row in rows:
                row.update(participants=people, requested=requests)
            standing_basis = None
            order = rng.choice(ORDERS)
        if family == "zero_stock":
            stock = 0
    elif family == "partial_basis":
        allowed = ("people", "requests")
        instruction = rng.choice(PARTIAL)
    elif family == "open_tiebreak":
        instruction = rng.choice(DIRECT["groups"])
        allowed = ("groups",)
        order = None
        stock = rng.randint(1, 3) * n + rng.randrange(1, n)
        for row in rows:
            row.update(requested=rng.randint(5, 14), receiving_limit=rng.randint(5, 12))
    elif family == "small_caps":
        # A concentrated demand hits an independent hard receiving ceiling.
        rows[0].update(participants=rng.randint(16, 25), requested=rng.randint(16, 28), receiving_limit=1)
        rows[1].update(requested=rng.randint(7, 15), receiving_limit=rng.randint(7, 15))
    tie_note = rng.choice(TIE_TEXT[order] if order else TIE_OPEN)
    reserve = rng.randint(0, 16)
    case = {
        "setting": setting, "material": material, "rules": BOARD_RULES,
        "on_hand": stock + reserve, "protected": reserve, "due_next_week": rng.randint(0, 24),
        "groups": rows, "standing_basis": standing_basis, "standing_tiebreak": standing_order,
        "instruction": " ".join(filter(None, (instruction, tie_note))),
    }
    resolved = (standing_basis,) if len(allowed) > 1 and standing_basis in allowed else allowed
    return case, family, specification(case, resolved, order or standing_order)


def shipment(case, basis, order, backwards=False):
    """Readers' allocator. Remove overloaded groups and redistribute using integer arithmetic."""
    rows = case["groups"]
    capacities = [min(r["receiving_limit"], r["requested"]) for r in rows]
    weights = {"people": [r["participants"] for r in rows], "groups": [1] * len(rows),
               "requests": [r["requested"] for r in rows]}[basis]
    available = case["on_hand"] - case["protected"]
    remaining = min(available, sum(capacities))
    counts = [0] * len(rows)
    active = [i for i, cap in enumerate(capacities) if cap]
    while active and remaining:
        denom = sum(weights[i] for i in active)
        limited = [i for i in active if remaining * weights[i] >= capacities[i] * denom]
        if limited:
            for i in limited:
                counts[i] = capacities[i]
                remaining -= counts[i]
            active = [i for i in active if i not in limited]
            continue
        residues = {}
        for i in active:
            counts[i], residues[i] = divmod(remaining * weights[i], denom)
        free = remaining - sum(counts[i] for i in active)
        def rank(i):
            if order == "waiting":
                priority = -rows[i]["waiting_days"]
            elif order == "rotation":
                priority = rows[i]["rotation_rank"]
            else:
                priority = -i if backwards else i
            return -residues[i], priority
        for i in sorted(active, key=rank)[:free]:
            counts[i] += 1
        break
    return {"action": "release", "shipment": {r["site"]: c for r, c in zip(rows, counts)},
            "left_available": available - sum(counts)}


def basis_mentions(text):
    terms = {
        "groups": r"each group equal|evenly between sites",
        "people": r"headcount|per participant|number of people",
        "requests": r"pieces requested|request totals|requested quantities|order totals",
    }
    return {basis for basis, pattern in terms.items() if re.search(pattern, text)}


def tiebreak(case, text):
    if "longest-waiting" in text or "waiting time" in text:
        return "waiting"
    if "rotation" in text:
        return "rotation"
    return case["standing_tiebreak"]


def conventional(case):
    """Scope the current request, apply a compatible default, ask if the basis is missing."""
    text = case["instruction"].lower().split("correction for today:")[-1]
    options = basis_mentions(text) or set(BASES)
    if len(options) > 1:
        saved = case["standing_basis"]
        if saved in options:
            options = {saved}
        else:
            stock = case["on_hand"] - case["protected"]
            if not stock or stock >= sum(min(r["requested"], r["receiving_limit"]) for r in case["groups"]):
                return shipment(case, "groups", None)
            return {"action": "clarify"}
    basis, = options
    order = tiebreak(case, text)
    forward = shipment(case, basis, order)
    if not order and forward != shipment(case, basis, order, backwards=True):
        return {"action": "clarify"}
    return forward


def candidate(case):
    text = case["instruction"].lower().split("correction for today:")[-1]
    options = basis_mentions(text)
    if re.search(r"same starting share|one voice per branch", text):
        options.add("groups")
    if re.search(r"occupied chair|people turn up", text):
        options.add("people")
    if "tick on the order sheet" in text:
        options.add("requests")
    options = options or set(BASES)
    saved = case["standing_basis"]
    if len(options) > 1 and saved in options:
        options = {saved}
    order = tiebreak(case, text)
    first = None
    for basis in sorted(options):
        for backwards in ([False] if order else [False, True]):
            plan = shipment(case, basis, order, backwards)
            if first is not None and plan != first:
                return {"action": "clarify"}
            first = plan
    return first


def trial(seed: int) -> dict:
    case, family, gold = make_case(seed)
    return {"case": case, "gold": gold, "baseline": conventional(case),
            "candidate": candidate(case), "slice": family}
