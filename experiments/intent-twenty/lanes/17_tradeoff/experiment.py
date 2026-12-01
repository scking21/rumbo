"""Selection of a proposed deployment configuration using measured constraints."""
import random
import re
from fractions import Fraction


FAMILIES = ("speed_floor", "cost_two_limits", "conditional_tie", "unranked",
            "missing_unit", "infeasible", "transfer_retention")

GOALS = {
    "latency": ("Select the fastest passing replacement.", "Minimize p95 latency."),
    "cost": ("Select the cheapest passing replacement.", "Minimize serving cost."),
    "latency,cost": ("Select the fastest, using price only to break speed ties.",
                     "Minimize p95 latency, then serving cost."),
    "cost,latency": ("Select the cheapest, using speed only to break price ties.",
                     "Minimize serving cost, then p95 latency."),
    "unranked": ("Keep both latency and cost as low as possible. I have no priority between them.",
                 "Optimize speed and price. I have no priority between them."),
}


def as_percent(bp):
    return f"{bp // 100}.{bp % 100:02d}%"


def generate(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    acc = rng.randint(7200, 9730)
    latency = rng.randint(25, 160)
    loss = rng.randint(1, 8)
    mode = rng.choice(("points", "relative"))
    delay = rng.randint(1, 26)
    delay_mode = rng.choice(("ms", "relative"))
    goal = rng.choice(("latency", "cost", "latency,cost", "cost,latency"))
    if family == "speed_floor":
        goal, delay_mode = rng.choice(("latency", "latency,cost")), None
    elif family == "cost_two_limits":
        goal = rng.choice(("cost", "cost,latency"))
    elif family == "unranked":
        goal = "unranked"
    elif family == "missing_unit":
        mode = "unknown"
    elif family == "transfer_retention":
        mode, delay_mode = "relative", "relative"

    point_floor = acc - loss * 100
    relative_floor = (acc * (100 - loss) + 99) // 100
    floor = point_floor if mode == "points" else relative_floor
    ceiling = latency + delay if delay_mode == "ms" else latency * (100 + delay) // 100
    low = rng.randint(5, latency - 4)
    price = rng.randint(5, 80)
    if family == "conditional_tie":
        primary = rng.choice(("latency", "cost"))
        secondary = "cost" if primary == "latency" else "latency"
        goal = rng.choice((primary, primary + "," + secondary))
        # Sometimes even the authorized secondary criterion ties.
        gap = rng.choice((0, 1, 2))
        rows = [(acc, low, price),
                (floor, low if primary == "latency" else low + gap,
                 price if primary == "cost" else price + gap)]
    elif family == "unranked":
        rows = [(acc, low, price),
                (floor, low + rng.randint(1, 3), price + rng.choice((-2, 0, 2)))]
    elif family == "missing_unit":
        # The middle configuration passes only the percentage-point reading.
        gap = rng.choice((-2, 2))
        rows = [(point_floor + rng.randrange(relative_floor - point_floor), low, price),
                (acc, low + gap, price + gap)]
    elif family == "infeasible":
        rows = [(floor - 1, low, price), (acc, ceiling + 1, price - 2)]
    else:
        rows = [(floor, low, price + 3), (floor + 1, ceiling, price),
                (floor - 1, low - 1, price - 2), (acc, ceiling + 1, price - 1)]
    # In every family, add independent measured choices, including distractors.
    for _ in range(rng.randint(1, 4)):
        if family == "infeasible":
            rows.append((floor - rng.randint(1, 200), low, rng.randint(1, 95)))
        else:
            rows.append((rng.randint(point_floor - 100, min(10000, acc + 200)),
                         rng.randint(low, ceiling + 12), rng.randint(price, price + 30)))

    if family == "transfer_retention":
        accuracy_clause = f"Retain at least {100-loss}% of the current release's accuracy."
        delay_clause = f"Cap p95 at {100+delay}% of the current release's latency."
    else:
        units = {"points": " percentage points", "relative": "% relative", "unknown": ""}
        accuracy_clause = rng.choice((
            f"Allow an accuracy drop of at most {loss}{units[mode]} from the current release.",
            f"Maximum accuracy loss versus current is {loss}{units[mode]}."
        ))
        if delay_mode:
            delay_unit = " ms" if delay_mode == "ms" else "%"
            delay_clause = rng.choice((
                f"Allow a p95 increase of at most {delay}{delay_unit} over current.",
                f"Maximum latency increase versus current is {delay}{delay_unit}."
            ))
        else:
            delay_clause = "Latency has no hard ceiling."
    prose = [accuracy_clause, delay_clause, rng.choice(GOALS[goal])]
    rng.shuffle(prose)
    names = rng.sample(("ash", "birch", "cedar", "elm", "fir", "larch", "oak", "pine",
                        "spruce", "yew", "maple", "alder"), len(rows))
    configs = [{"name": n, "accuracy": as_percent(a), "p95_ms": t, "cents_per_batch": p}
               for n, (a, t, p) in zip(names, rows)]
    rng.shuffle(configs)
    request = " ".join((*prose, "Ask only if clarification changes the recommendation or a limit must change."))
    case = {"request": request, "current": {"accuracy": as_percent(acc), "p95_ms": latency},
            "previous": {"accuracy": as_percent(rng.randint(6800, 9850)), "p95_ms": rng.randint(22, 180)},
            "replacements": configs}
    # Oracle receives the numeric design prior to rendering or shuffling the public table.
    design = (acc, latency, loss, mode, delay, delay_mode, goal, list(zip(names, rows)))
    return case, design, family


def oracle(design):
    acc, latency, loss, unit, delay, delay_unit, objective, options = design
    modes = ("points", "relative") if unit == "unknown" else (unit,)
    outcomes = []
    for mode in modes:
        limit = Fraction(loss) if mode == "points" else Fraction(acc, 100) * Fraction(loss, 100)
        max_increase = delay if delay_unit == "ms" else Fraction(latency * delay, 100)
        passing = [(name, (t, p)) for name, (a, t, p) in options
                   if Fraction(acc - a, 100) <= limit and
                   (delay_unit is None or t - latency <= max_increase)]
        if not passing:
            outcomes.append({"ask": "which_limit_may_change"})
            continue
        if objective == "unranked":
            winners = [name for name, pair in passing if all(
                pair[0] <= other[0] and pair[1] <= other[1] for _, other in passing)]
            if not winners:
                outcomes.append({"ask": "prioritize_cost_or_latency"})
                continue
        else:
            columns = [0 if col == "latency" else 1 for col in objective.split(",")]
            ordered = [(name, tuple(pair[col] for col in columns)) for name, pair in passing]
            winners = [name for name, score in ordered if all(score <= target for _, target in ordered)]
        if len(winners) == 1:
            outcomes.append({"select": winners[0]})
        else:
            outcomes.append({"ask": "which_tied_config", "options": sorted(winners)})
    return outcomes[0] if all(o == outcomes[0] for o in outcomes) else {"ask": "accuracy_loss_unit"}


def read_request(case):
    text = case["request"].lower()
    if "retain at least" in text:
        loss = 100 - int(re.search(r"retain at least (\d+)%", text)[1])
        unit = "relative"
    else:
        match = re.search(r"(?:drop of at most|loss versus current is) (\d+)( percentage points|% relative)?", text)
        loss = int(match[1])
        unit = {" percentage points": "points", "% relative": "relative", None: "unknown"}[match[2]]
    if "cap p95 at" in text:
        factor = int(re.search(r"cap p95 at (\d+)%", text)[1])
        max_ms = case["current"]["p95_ms"] * factor // 100
    else:
        match = re.search(r"(?:p95 increase of at most|latency increase versus current is) (\d+)( ms|%)", text)
        max_ms = None
        if match:
            reference = case["current"]["p95_ms"]
            extra = int(match[1])
            max_ms = reference + (extra if match[2] == " ms" else reference * extra // 100)
    if "no priority" in text:
        metrics = ()
    elif "fastest" in text or "minimize p95" in text:
        metrics = ("p95_ms", "cents_per_batch") if "then" in text or "break" in text else ("p95_ms",)
    else:
        metrics = ("cents_per_batch", "p95_ms") if "then" in text or "break" in text else ("cents_per_batch",)
    return loss, unit, max_ms, metrics


def bp(accuracy):
    return int(accuracy.removesuffix("%").replace(".", ""))


def solve_reading(case, loss, unit, max_ms, metrics):
    current_bp = bp(case["current"]["accuracy"])
    min_scaled = (100 * (current_bp - 100 * loss) if unit == "points"
                  else current_bp * (100 - loss))
    eligible = [r for r in case["replacements"] if 100 * bp(r["accuracy"]) >= min_scaled
                and (max_ms is None or r["p95_ms"] <= max_ms)]
    if not eligible:
        return {"ask": "which_limit_may_change"}
    if not metrics:
        low_latency = min(r["p95_ms"] for r in eligible)
        low_cost = min(r["cents_per_batch"] for r in eligible)
        eligible = [r for r in eligible if (r["p95_ms"], r["cents_per_batch"]) == (low_latency, low_cost)]
        if not eligible:
            return {"ask": "prioritize_cost_or_latency"}
    for field in metrics:
        minimum = min(r[field] for r in eligible)
        eligible = [r for r in eligible if r[field] == minimum]
    if len(eligible) == 1:
        return {"select": eligible[0]["name"]}
    return {"ask": "which_tied_config", "options": sorted(r["name"] for r in eligible)}


def baseline(case):
    """Constraint-aware ranker that asks first whenever a required unit is omitted."""
    loss, unit, max_ms, metrics = read_request(case)
    if unit == "unknown":
        return {"ask": "accuracy_loss_unit"}
    return solve_reading(case, loss, unit, max_ms, metrics)


def candidate(case):
    """Compare exact actions justified under the two plausible omitted units."""
    loss, unit, max_ms, metrics = read_request(case)
    if unit != "unknown":
        return solve_reading(case, loss, unit, max_ms, metrics)
    points = solve_reading(case, loss, "points", max_ms, metrics)
    relative = solve_reading(case, loss, "relative", max_ms, metrics)
    return points if points == relative else {"ask": "accuracy_loss_unit"}


def trial(seed):
    case, design, family = generate(seed)
    return {"case": case, "gold": oracle(design), "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
