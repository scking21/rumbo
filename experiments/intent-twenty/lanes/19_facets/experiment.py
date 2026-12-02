"""Retrieval with nested facet scope. Predictions depend only on the public case."""
import random
import re


# Canonical catalog labels and search synonyms. The interface returns listing IDs.
DOMAINS = {
    "rail": ("itineraries", "leg", "legs", {
        "bike space": ("bike storage", "cycle spaces"),
        "step-free access": ("level boarding", "step-free boarding"),
        "quiet coach": ("quiet carriage", "quiet zone"),
        "power sockets": ("power outlets", "plug sockets"),
        "seat reservations": ("reservable seats", "reserved seating"),
        "wi-fi": ("wifi", "wireless internet"),
    }),
    "lodging": ("hotels", "room", "rooms", {
        "twin beds": ("two single beds", "twin bedding"),
        "kitchenette": ("cooking corner", "mini kitchen"),
        "balcony": ("private balcony", "outdoor balcony"),
        "bathtub": ("soaking tub", "bath tub"),
        "air conditioning": ("air-con", "room cooling"),
        "desk": ("writing desk", "work desk"),
    }),
    "courses": ("courses", "section", "sections", {
        "captions": ("live captioning", "closed captions"),
        "evening start": ("evening schedule", "after-work start"),
        "lab time": ("lab sessions", "hands-on lab"),
        "remote access": ("online attendance", "virtual attendance"),
        "office hours": ("tutor hours", "instructor hours"),
        "small group": ("small class", "limited class size"),
    }),
}

SYNONYMS = {
    domain: {
        facet: re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, (facet, *aliases))) + r")(?!\w)")
        for facet, aliases in schema[3].items()
    }
    for domain, schema in DOMAINS.items()
}
SCOPE = re.compile(
    r"(?P<ask>ask me (?:first|which)|check with me before|scope is undecided)"
    r"|(?P<same>same (?:leg|room|section)|single (?:leg|room|section)|"
    r"one (?:leg|room|section) (?:has|offers|with)|must coincide|"
    r"do not split|don't split|can't be split|cannot be split|"
    r"different (?:legs|rooms|sections) (?:won't|will not) work)"
    r"|(?P<any>may be split|can be split|can spread|may spread|across the (?:legs|rooms|sections)|"
    r"different (?:legs|rooms|sections) (?:are fine|are ok|will work)|"
    r"need(?:n't| not) (?:coincide|share)|need not be on the same (?:leg|room|section))"
)


def read_request(case):
    query = case["request"].lower().replace("’", "'")
    wanted = {facet for facet, pattern in SYNONYMS[case["domain"]].items() if pattern.search(query)}
    scope = "same"
    for match in SCOPE.finditer(query):
        scope = match.lastgroup
    return wanted, scope


def results(ids):
    return {"action": "return", "ids": sorted(ids)}


def clarification():
    return {"action": "clarify", "field": "facet_scope"}


def baseline(case):
    """Root-document postings, with the same aliases and clarification rules."""
    wanted, scope = read_request(case)
    if scope == "ask":
        return clarification()
    children = DOMAINS[case["domain"]][2]
    postings = {facet: set() for facet in wanted}
    for listing in case["records"]:
        for child in listing[children]:
            for facet in child["features"]:
                if facet in postings:
                    postings[facet].add(listing["id"])
    return results(set.intersection(*postings.values()) if postings else set())


def candidate(case):
    """For local requirements, intersect postings before projecting to the listing."""
    wanted, scope = read_request(case)
    if scope == "ask":
        return clarification()
    children = DOMAINS[case["domain"]][2]
    postings = {facet: set() for facet in wanted}
    for listing in case["records"]:
        for number, child in enumerate(listing[children]):
            key = (listing["id"], number) if scope == "same" else listing["id"]
            for facet in child["features"]:
                if facet in postings:
                    postings[facet].add(key)
    matches = set.intersection(*postings.values()) if postings else set()
    if scope == "same":
        return results({listing for listing, number in matches})
    return results(matches)


def oracle(records, child_field, wanted, scope):
    """A direct existential scan over the generation specification; no text parsing."""
    if scope == "ask":
        return {"action": "clarify", "field": "facet_scope"}
    matches = []
    for record in records:
        rows = [row["features"] for row in record[child_field]]
        if scope == "same":
            passes = any(all(feature in row for feature in wanted) for row in rows)
        else:
            passes = all(any(feature in row for row in rows) for feature in wanted)
        if passes:
            matches.append(record["id"])
    return {"action": "return", "ids": sorted(matches)}


def format_list(words):
    return " and ".join(words) if len(words) < 3 else ", ".join(words[:-1]) + " and " + words[-1]


def make_request(rng, family, schema, wanted):
    listings, unit, units, aliases = schema
    keywords = format_list([rng.choice((key, *aliases[key])) for key in wanted])
    prefix = rng.choice(("Find", "Show me", "Shortlist", "Return"))
    root = f"{prefix} {listings} with {keywords}."
    local = (
        f"{prefix} {listings} where one {unit} offers {keywords}.",
        f"{root} The requirements must coincide.",
        f"{root} Different {units} won't work.",
        f"{root} Don't split the requirements.",
    )
    spread = (
        f"{root} Different {units} are fine.",
        f"{root} These need not be on the same {unit}.",
        f"{root} The amenities may be split.",
        f"{prefix} {listings} offering {keywords} across the {units}.",
    )
    if family == "unspecified":
        return root, "same"
    if family == "spread":
        return rng.choice(spread), "any"
    if family == "correction":
        if rng.randrange(2):
            return f"{rng.choice(spread)} On second thought, they must coincide.", "same"
        return f"{rng.choice(local)} Actually, different {units} will work.", "any"
    if family == "scope-question":
        # The user expressly wants to decide how to resolve the alternatives.
        return (f"{root} Should these share a {unit} or can they be split? "
                + rng.choice(("Ask me first.", "Check with me before deciding.")), "ask")
    if family == "idiomatic-spread":
        return root + rng.choice((
            f" I'm happy to piece the list together from whichever {units} offer them.",
            f" If the first {unit} only ticks some boxes, the others can cover the rest.",
            f" A mix and match of {units} suits me.",
        )), "any"
    if family == "single":
        return rng.choice((root, *spread, *local)), "same"  # identical answers for one facet
    if family == "no-match" and rng.randrange(2):
        return rng.choice(spread), "any"
    return rng.choice(local), "same"


FAMILIES = ("local", "unspecified", "spread", "correction", "scope-question",
            "single", "no-match", "no-split-witness", "idiomatic-spread")


def generate(seed):
    rng = random.Random(seed)
    family = FAMILIES[seed % len(FAMILIES)]
    domain = rng.choice(tuple(DOMAINS))
    schema = DOMAINS[domain]
    facets = list(schema[3])
    wanted = rng.sample(facets, 1 if family == "single" else rng.choice((2, 2, 3)))
    text, scope = make_request(rng, family, schema, wanted)
    extras = [f for f in facets if f not in wanted]
    records = []
    for slot, code in enumerate(rng.sample(range(10, 100), rng.randint(4, 8))):
        if slot == 0:
            rows = [wanted + rng.sample(extras, rng.randint(0, len(extras)))]
        elif slot == 1:
            rows = [[f] + rng.sample(extras, rng.randrange(len(extras) + 1)) for f in wanted]
        else:
            rows = [[f for f in facets if rng.random() < 0.32] for _ in range(rng.randint(0, 4))]
        if family == "no-match":
            for row in rows:
                if wanted[-1] in row:
                    row.remove(wanted[-1])
        elif family == "no-split-witness":
            # A flattening-safe negative control; multiple children can still disagree.
            rows = [row for row in rows if not set(wanted).intersection(row) or set(wanted) <= set(row)]
        for row in rows:
            rng.shuffle(row)
        rng.shuffle(rows)
        records.append({"id": f"{domain[0].upper()}{code}",
                        schema[2]: [{"features": row} for row in rows]})
    rng.shuffle(records)
    return {"domain": domain, "request": text, "records": records}, family, wanted, scope


def trial(seed):
    case, family, wanted, scope = generate(seed)
    expected = oracle(case["records"], DOMAINS[case["domain"]][2], wanted, scope)
    return {"case": case, "gold": expected, "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
