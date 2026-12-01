"""Choose whole records for a downstream operator with a character-limited handoff."""
from collections import namedtuple
from heapq import heappop, heappush
import random
import re


Record = namedtuple("Record", "kind key links action text cost")
HOLD = {"action": "request_more_space"}
WORD = re.compile(r"[a-z0-9]+")
SUBJECTS = ("quarterly atlas", "studio proof", "annual digest", "winter catalog",
            "press folio", "archive index", "supplier exhibit", "gallery guide")
RECIPIENTS = ("print desk", "archive", "gallery", "studio", "editorial", "records desk")
FORMATS = ("PDF", "TIFF", "SVG", "PNG")
HANDLING = ("sealed", "standard", "watermarked")
NOTES = ("Rechecked during the shift change.", "Applies to the signed edition only.",
         "Use the registered production copy.", "Recorded in the dispatch log.",
         "Reviewed with the project coordinator.")
SERIES = ("KITE", "LARK", "IBIS", "TERN", "LYNX", "ORCA")


def parse(lines):
    records = {}
    for line in lines:
        heading, payload, _ = line.split(" | ", 2)
        kind, key = heading.split()
        if kind == "DISPATCH":
            recipient, encoding, handling = payload.split(" / ")
            action = {"action": "send", "recipient": recipient, "encoding": encoding,
                      "handling": handling, "supported": True}
            links = ()
        else:
            action = None
            links = tuple(payload.split(" or "))
        records[key] = Record(kind, key, links, action, line, len(line) + 1)
    return records


def consume(order, handoff):
    """Only selected, unmodified records are visible to the downstream operator."""
    records = parse(handoff)
    if order not in records or records[order].kind != "ORDER":
        return HOLD.copy()
    remaining = [order]
    seen = set()
    while remaining:
        key = remaining.pop()
        if key in seen or key not in records:
            continue
        seen.add(key)
        record = records[key]
        if record.action:
            return record.action
        remaining.extend(record.links)
    return HOLD.copy()


def baseline_pack(case):
    """Greedy query relevance and size with bonuses for cited and dispatch records."""
    records = parse(case["sources"])
    order, room = case["order"], case["budget"]
    root = records.get(order)
    if root is None or root.cost > room:
        return []
    query = set(WORD.findall(case["request"].lower()))
    base = {r.key: len(query.intersection(WORD.findall(r.text.lower())))
            + (4 if r.kind == "DISPATCH" else 0) for r in records.values()}
    packed = [root.text]
    room -= root.cost
    reachable = set(root.links)
    selected = {order}
    while True:
        options = (r for r in records.values() if r.key not in selected and r.cost <= room)
        best = max(options, default=None,
                   key=lambda r: ((base[r.key] + 12 * (r.key in reachable)) / r.cost,
                                  -r.cost, r.key))
        if best is None:
            break
        selected.add(best.key)
        packed.append(best.text)
        room -= best.cost
        # A newly packed prerequisite can connect something packed earlier.
        frontier = [best.key] if best.key in reachable else []
        while frontier:
            entry = records[frontier.pop()]
            if entry.action:
                return packed
            for child in entry.links:
                if child not in reachable:
                    reachable.add(child)
                    if child in selected:
                        frontier.append(child)
    return packed


def candidate_pack(case):
    """Find the cheapest complete path, pruning prefixes over the character budget."""
    records = parse(case["sources"])
    order, limit = case["order"], case["budget"]
    root = records.get(order)
    if root is None or root.cost > limit:
        return []
    queue = [(root.cost, order)]
    distance = {order: root.cost}
    previous = {}
    while queue:
        cost, key = heappop(queue)
        if cost != distance[key]:
            continue
        record = records[key]
        if record.action:
            path = [record.text]
            while key != order:
                key = previous[key]
                path.append(records[key].text)
            return path[::-1]
        for child in record.links:
            if child not in records:
                continue
            price = cost + records[child].cost
            if price <= limit and price < distance.get(child, limit + 1):
                distance[child] = price
                previous[child] = key
                heappush(queue, (price, child))
    return []


def baseline(case):
    return consume(case["order"], baseline_pack(case))


def candidate(case):
    return consume(case["order"], candidate_pack(case))


def make_case(seed):
    rng = random.Random(seed)
    family = rng.choice(("single_route", "competing_routes", "missing_reference",
                         "one_character_short", "roomy", "wide_index"))
    job = f"{rng.choice(SERIES)}-{rng.randrange(100, 10000)}"
    subject = rng.choice(SUBJECTS)
    recipient = rng.choice(RECIPIENTS)
    encoding = rng.choice(FORMATS)
    handling = rng.choice(HANDLING)
    intended = (recipient, encoding, handling)
    goal = {"action": "send", "recipient": recipient, "encoding": encoding,
            "handling": handling, "supported": True}
    instruction = rng.choice(("Send the {subject} for {job} using its approved dispatch instructions.",
                              "Deliver the signed {subject} under order {job} as authorized.",
                              "For the {subject}, carry out the delivery authorized by {job}."))
    request = instruction.format(subject=subject, job=job)
    pool = iter(rng.sample(range(100, 999), 50))

    def next_key():
        return f"{rng.choice('ABCFMP')}{next(pool)}"

    def note():
        tags = rng.choice(("", subject, f"{job} {subject}"))
        notes = rng.sample(NOTES, rng.choice((0, 0, 1, 2)))
        return " ".join([tags, *notes]).strip() or "Filed."

    def emit(kind, key, values, description):
        joiner = " / " if kind == "DISPATCH" else " or "
        return f"{kind} {key} | {joiner.join(values)} | {description}"

    count = {"single_route": 1, "competing_routes": 2, "missing_reference": 2,
             "one_character_short": 2, "roomy": 3, "wide_index": rng.randint(4, 5)}[family]
    sources, starts, valid_route_costs = [], [], []
    for branch in range(count):
        depth = rng.randint(1, 3)
        dead = (family == "missing_reference" and branch == 0
                or family == "wide_index" and branch % 2 == 1)
        if dead:
            depth = max(2, depth)
        keys = [next_key() for _ in range(depth)]
        starts.append(keys[0])
        path = [emit("ROUTE", key, [succ], note()) for key, succ in zip(keys, keys[1:])]
        if not dead:
            path.append(emit("DISPATCH", keys[-1], intended, note()))
            valid_route_costs.append(sum(len(line) + 1 for line in path))
        sources.extend(path)
    rng.shuffle(starts)
    root = emit("ORDER", job, starts, note())
    sources.append(root)

    # A neighboring job has a similar identifier, topical language and a plausible
    # dispatch record. Some unrelated records even have the correct field values.
    for i in range(rng.randint(1, 3)):
        adjacent = f"{job}{'BCE'[i]}"
        key = next_key()
        other = intended if rng.random() < 0.30 else (
            rng.choice(RECIPIENTS), rng.choice(FORMATS), rng.choice(HANDLING))
        sources.append(emit("ORDER", adjacent, [key], subject))
        sources.append(emit("DISPATCH", key, other, rng.choice((subject, job, "Filed."))))
    rng.shuffle(sources)

    # Independent generation truth knows which branches were constructed complete.
    minimum = len(root) + 1 + min(valid_route_costs)
    if family == "one_character_short":
        budget = minimum - 1
    elif family == "roomy":
        budget = sum(len(line) + 1 for line in sources)
    else:
        budget = minimum + rng.choice((0, 0, rng.randrange(1, 70)))
    public = {"order": job, "request": request, "budget": budget, "sources": sources}
    return public, (goal if budget >= minimum else HOLD.copy()), family


def trial(seed):
    case, gold, family = make_case(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
