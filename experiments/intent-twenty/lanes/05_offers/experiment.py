"""Recommendation only. All checkout evidence is synthetic and expressed in cents."""

import itertools
import random
import re


FIELDS = ("member", "remote_zone")
FAMILIES = ("everyday", "mixed_packs", "fee_cliff", "discount_pivotal",
            "unknown_irrelevant", "crossed_quotes", "impossible", "exact_cap")
PASS = {"action": "pass"}


def money(cents):
    return f"${cents // 100}.{cents % 100:02d}"


def recommend(code):
    return {"action": "recommend", "code": code}


def clarify(fields):
    return {"action": "clarify", "fields": sorted(fields)}


def make_case(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    count = rng.randrange(2, 10)
    cap = rng.randrange(2500, 23001)
    hour = rng.randrange(20, 451) if rng.random() < 0.8 else 0
    gram = rng.randrange(5, 91) if hour == 0 or rng.random() < 0.65 else 0
    known = {field: rng.choice((True, False)) for field in FIELDS}
    size = rng.randrange(3, 6)
    codes = rng.sample([f"{chr(65+k)}{j}" for k in range(10) for j in range(1, 10)], size)
    offers = []
    for code in codes:
        unit = rng.randrange(700, 4501)
        packs = {1: unit}
        for pack in rng.sample(range(2, 7), rng.choice((1, 2))):
            packs[pack] = unit * pack * rng.randrange(62, 101) // 100
        offers.append({"code": code, "packs": sorted(packs.items()),
                       "fee": rng.randrange(0, 701), "remote_extra": rng.randrange(0, 2301),
                       "member_credit": rng.randrange(0, 1501), "hours": rng.randrange(3, 28),
                       "grams": 10 * rng.randrange(7, 43)})

    a, b = offers[:2]
    if family in ("mixed_packs", "fee_cliff", "discount_pivotal", "unknown_irrelevant",
                  "crossed_quotes", "exact_cap"):
        # Isolate the relevant price mechanism while leaving preference-sensitive distractors.
        unit = rng.randrange(650, 2501)
        for item in offers:
            item.update(packs=[(1, unit * 5)], fee=rng.randrange(25, 626),
                        remote_extra=0, member_credit=0)
        b.update(hours=a["hours"], grams=a["grams"])
        base = unit * count
        gap = rng.randrange(20, min(650, unit))
        if family == "mixed_packs":
            pack = rng.randint(3, 6)
            count = pack + 1
            base = (pack + 1) * unit
            a.update(packs=[(1, unit), (pack, pack * unit - gap * 2)], fee=0)
            b.update(packs=[(count, base - gap)], fee=0)
            cap = base + rng.randrange(0, unit + 1)
        else:
            a.update(packs=[(count, base)], fee=0)
            b.update(packs=[(count, base + gap)], fee=0)
            cap = base + gap * 3
            if family == "fee_cliff":
                a["fee"] = gap * rng.randrange(2, 5)
                cap = base + gap
            elif family == "discount_pivotal":
                known["member"] = None
                b["member_credit"] = gap * 2
            elif family == "unknown_irrelevant":
                known = dict.fromkeys(FIELDS)
                for item in (a, b):
                    item.update(member_credit=gap, remote_extra=gap)
            elif family == "crossed_quotes":
                # The two global checkout extremes favor B. A wins without either adjustment.
                known = dict.fromkeys(FIELDS)
                b["member_credit"] = gap * 2
                a["remote_extra"] = gap * 2
            elif family == "exact_cap":
                cap = base
                b.update(hours=a["hours"] + rng.randrange(1, 6))
    elif family == "impossible":
        cap = rng.randrange(1, 550)
        known = dict.fromkeys(FIELDS)
        for item in offers:
            item["fee"] = cap + rng.randrange(1, 901)

    kind = rng.choice(("camp lanterns", "portable fans", "reading lights", "bike lights"))
    opener = rng.choice((f"I need at least {count} matching {kind}. My all-in limit is {money(cap)}.",
                         f"For {count} or more identical {kind}, keep checkout at or below {money(cap)}."))
    values = [f"one extra hour of runtime is worth {money(hour)}",
              f"saving ten grams per unit is worth {money(gram)}"]
    rng.shuffle(values)
    request = (opener + " Extra units have no value. For the whole order, " + " and ".join(values)
               + ". Break ties by lower total, then by code. Pick one design or pass if none fit. "
                 "Ask only about unknown facts that could change that decision.")
    rng.shuffle(offers)
    public = {"request": request, "checkout": known, "offers": offers,
              "terms": "Money in cents. Mix sealed packs of one design. Add the fee once. "
                       "Members deduct the credit once from merchandise, down to zero. "
                       "Remote-zone buyers pay the extra charge once."}
    return public, (count, cap, hour, gram), family


def oracle(case, intent):
    count, cap, hour, gram = intent
    prices = {}
    for offer in case["offers"]:
        packs = offer["packs"]
        # No positive-price optimal basket needs more than ceil(count / pack) of any size.
        choices = [range((count + size - 1) // size + 1) for size, _ in packs]
        prices[offer["code"]] = min(
            sum(n * p for n, (_, p) in zip(ns, packs)) for ns in itertools.product(*choices)
            if sum(n * k for n, (k, _) in zip(ns, packs)) >= count)
    worlds = {}
    for m, z in itertools.product((False, True), repeat=2):
        if any(case["checkout"][k] not in (None, value) for k, value in zip(FIELDS, (m, z))):
            continue
        rows = []
        for o in case["offers"]:
            paid = max(0, prices[o["code"]] - m * o["member_credit"]) + o["fee"] + z * o["remote_extra"]
            if paid <= cap:
                value = hour * o["hours"] - gram * (o["grams"] // 10)
                rows.append((value - paid, -paid, o["code"]))
        rows.sort(key=lambda r: (-r[0], -r[1], r[2]))
        worlds[m, z] = rows[0][2] if rows else None
    if len(set(worlds.values())) == 1:
        choice = next(iter(worlds.values()))
        return recommend(choice) if choice else PASS.copy()
    pivotal = []
    for index, field in enumerate(FIELDS):
        if any(x[index] != y[index] and x[1-index] == y[1-index] and worlds[x] != worlds[y]
               for x in worlds for y in worlds):
            pivotal.append(field)
    return clarify(pivotal)


def parse(request):
    count = int(re.search(r"(?:at least |For )(\d+)", request).group(1))
    def cents(anchor):
        dollars, pennies = re.search(anchor + r"\$(\d+)\.(\d{2})", request).groups()
        return int(dollars) * 100 + int(pennies)
    return (count, cents(r"(?:limit is |at or below )"), cents("extra hour of runtime is worth "),
            cents("saving ten grams per unit is worth "))


def evaluate_world(offers, costs, intent, facts):
    _, cap, h, g = intent
    ranking = []
    for o, goods in zip(offers, costs):
        if facts["member"]:
            goods = max(0, goods - o["member_credit"])
        total = goods + o["fee"] + (o["remote_extra"] if facts["remote_zone"] else 0)
        if total <= cap:
            ranking.append((total - h * o["hours"] + g * (o["grams"] // 10), total, o["code"]))
    return recommend(min(ranking)[2]) if ranking else PASS.copy()


def baseline(case):
    intent = parse(case["request"])
    count = intent[0]
    offers = case["offers"]
    costs = [min(((count + size - 1) // size) * price for size, price in o["packs"]) for o in offers]
    missing = [k for k, v in case["checkout"].items() if v is None]
    answers = []
    for optimistic in (False, True):
        facts = {**case["checkout"], **{k: (optimistic if k == "member" else not optimistic)
                                      for k in missing}}
        answers.append(evaluate_world(offers, costs, intent, facts))
    return answers[0] if answers[0] == answers[1] else clarify(missing)


def candidate(case):
    intent = parse(case["request"])
    count = intent[0]
    costs = []
    for offer in case["offers"]:
        needed = [0]
        for n in range(1, count + 1):
            needed.append(min(price + needed[max(0, n - size)] for size, price in offer["packs"]))
        costs.append(needed[count])
    missing = sorted(k for k, v in case["checkout"].items() if v is None)
    decisions = {}
    for state in itertools.product((False, True), repeat=len(missing)):
        facts = {**case["checkout"], **dict(zip(missing, state))}
        decisions[state] = evaluate_world(case["offers"], costs, intent, facts)
    ask = set()
    for state, decision in decisions.items():
        for i, field in enumerate(missing):
            if state[i]:
                continue
            neighbor = state[:i] + (True,) + state[i+1:]
            if decisions[neighbor] != decision:
                ask.add(field)
    return clarify(ask) if ask else next(iter(decisions.values()))


def trial(seed: int) -> dict:
    case, intent, family = make_case(seed)
    return {"case": case, "gold": oracle(case, intent), "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
