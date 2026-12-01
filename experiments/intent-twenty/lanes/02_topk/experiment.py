"""Choose proposals for a showcase from a scored submission table."""

import random
import re


FAMILIES = (
    "fixed_limit", "keep_ties", "minimum_shortfall", "up_to_shortfall",
    "rank_then_filter", "filter_then_rank", "seat_conflict", "ambiguous_tie",
    "clear_cutoff", "minimum_seats", "capacity_binds", "shift_scope",
    "minimum_with_ties", "all_tied", "late_tiebreak", "shift_budget",
)
TRACKS = ("climate", "mobility", "health", "education")
METRICS = (("impact", True), ("reach", True), ("cost", False))
GUIDE = (
    "The room's slot count is firm. For a minimum, take the smallest qualifying "
    "group and report a shortfall if the minimum is impossible. Ask before splitting "
    "a tie unless the organizer supplies a tiebreaker. Report selected IDs, or the "
    "IDs in the tie that needs a decision, in ascending ID order."
)


def make_case(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    k = rng.randint(2, 5)
    size = rng.randint(k + 3, k + 7)
    target, other = rng.sample(TRACKS, 2)
    field, high = rng.choice(METRICS)
    minimum = family in {"minimum_shortfall", "minimum_seats", "minimum_with_ties"}
    after = family in {"rank_then_filter", "shift_scope"}
    tie = {
        "keep_ties": "all", "minimum_with_ties": "all", "seat_conflict": "all",
        "ambiguous_tie": "ask", "clear_cutoff": "ask", "late_tiebreak": "late",
    }.get(family, "early")
    slots = rng.randint(k + 1, size)
    if family in {"seat_conflict", "shift_budget"}:
        slots = k
    if family in {"minimum_seats", "capacity_binds"}:
        slots = rng.randint(1, k - 1)
    ranks = sorted(rng.sample(range(10, 96), size), reverse=high)
    ids = rng.sample(range(100, 999), size)
    arrival = rng.sample(range(1, size + 1), size)
    chosen = {i for i in range(size) if rng.random() < 0.7}
    if family in {"rank_then_filter", "filter_then_rank", "shift_scope"}:
        chosen = set(range(1, k + 1)) | {size - 1}
    elif family in {"minimum_shortfall", "up_to_shortfall"}:
        chosen = set(rng.sample(range(size), rng.randrange(k)))
    elif family in {"keep_ties", "seat_conflict", "ambiguous_tie",
                    "minimum_with_ties", "late_tiebreak", "fixed_limit", "all_tied"}:
        chosen.update(range(k + 1))
        ranks[k] = ranks[k - 1]
        if family == "all_tied":
            ranks = [ranks[0]] * size
    elif family in {"minimum_seats", "clear_cutoff", "capacity_binds", "shift_budget"}:
        chosen.update(range(k + 1))
    proposals = []
    for i in range(size):
        row = {
            "id": "P" + str(ids[i]),
            "track": target if i in chosen else other,
            "submission": arrival[i],
            "impact": rng.randint(10, 95),
            "reach": rng.randint(10, 95),
            "cost": rng.randint(10, 95),
        }
        row[field] = ranks[i]
        proposals.append(row)
    rng.shuffle(proposals)

    metric = ("highest " if high else "lowest ") + field
    if minimum:
        count = rng.choice([f"at least {k}", f"a minimum of {k}"])
    elif family in {"keep_ties", "seat_conflict"}:
        count = f"the first {k}"
    elif family == "shift_budget":
        count = f"as many as the room holds, up to {k + 1}"
        k += 1
    else:
        count = rng.choice([f"up to {k}", f"at most {k}", f"as many as {k}"])
    if after:
        scope = (
            f"Choose {count} proposals across all tracks by {metric}. "
            f"Then keep only the {target} track. Leave any gaps empty."
        )
        if family == "shift_scope":
            scope = (
                f"Choose {count} proposals by {metric}. Every track competes for "
                f"the initial cut. Cross off proposals outside the {target} track "
                "once that cut is final. No backfill."
            )
    else:
        scope = rng.choice([
            f"From the {target} track, choose {count} proposals by {metric}.",
            f"Consider only the {target} track. Select {count} proposals by {metric}.",
        ])
    tie_text = {
        "early": ["Earlier submissions win ties.", "Break ties with the earliest submission."],
        "late": ["For tied scores, prefer the latest submission."],
        "all": ["Include everyone tied at the cutoff.", "Carry the whole cutoff tie forward."],
        "ask": [""],
    }
    task = (scope + " " + rng.choice(tie_text[tie])).strip()
    case = {"request": task, "desk_rules": GUIDE, "slots": slots, "proposals": proposals}
    intent = (k, minimum, after, tie, target, field, high)
    return case, intent, family


def gold(case, intent):
    """Membership oracle using counts of strict predecessors, without sorting scores."""
    target_count, minimum, after, tie, track, field, high = intent
    rows = [r for r in case["proposals"] if after or r["track"] == track]
    room = case["slots"]
    possible = min(room, len(rows))
    if minimum and possible < target_count:
        return {"action": "report_shortfall", "required": target_count, "available": possible}
    cutoff = min(target_count, possible)
    selected = []
    for row in rows:
        beats = sum((r[field] > row[field]) if high else (r[field] < row[field]) for r in rows)
        if beats >= cutoff:
            continue
        peers = [r for r in rows if r[field] == row[field]]
        if beats + len(peers) > cutoff:
            if tie == "ask" or (tie == "all" and beats + len(peers) > room):
                return {"action": "ask_tie", "ids": sorted(r["id"] for r in peers)}
            if tie in {"early", "late"}:
                ahead = sum(
                    (p["submission"] < row["submission"]) if tie == "early"
                    else (p["submission"] > row["submission"]) for p in peers
                )
                if beats + ahead >= cutoff:
                    continue
        if row["track"] == track:
            selected.append(row["id"])
    return {"action": "select", "ids": sorted(selected)}


def read_common(case):
    text = case["request"].lower()
    n = int(re.search(r"\b\d+\b", text).group())
    track = re.search(r"the (\w+) track\b", text)[1]
    direction, metric = re.search(r"(highest|lowest) (\w+)", text).groups()
    ordered = sorted(case["proposals"], key=lambda p: p[metric], reverse=direction == "highest")
    return text, n, track, metric, ordered


def baseline(case):
    """A conventional rank-and-truncate reader with explicit tie and feasibility checks."""
    text, k, track, metric, ordered = read_common(case)
    post = "across all tracks" in text or "no backfill" in text
    pool = [r for r in ordered if post or r["track"] == track]
    room = case["slots"]
    if ("at least" in text or "minimum of" in text) and min(len(pool), room) < k:
        return {"action": "report_shortfall", "required": k, "available": min(len(pool), room)}
    later = "latest submission" in text
    if "submission" in text:
        pool = sorted(pool, key=lambda p: p["submission"], reverse=later)
        pool.sort(key=lambda p: p[metric], reverse="highest" in text)
    count = min(k, room)
    picked = pool[:count]
    if len(pool) > count and pool[count][metric] == picked[-1][metric]:
        group = [p for p in pool if p[metric] == pool[count][metric]]
        if "cutoff" in text:
            picked += [p for p in pool[count:] if p[metric] == pool[count][metric]]
            picked = picked[:room]
        elif "submission" not in text:
            return {"action": "ask_tie", "ids": sorted(p["id"] for p in group)}
    return {"action": "select", "ids": sorted(p["id"] for p in picked if p["track"] == track)}


def candidate(case):
    """Interpret scope, cardinality, whole-group policy and hard capacity separately."""
    text, k, track, metric, ordered = read_common(case)
    post = bool(re.search(r"across all tracks.*then keep", text))
    pool = [r for r in ordered if post or r["track"] == track]
    minimum = bool(re.search(r"at least|a minimum of", text))
    feasible = min(len(pool), case["slots"])
    if minimum and k > feasible:
        return {"action": "report_shortfall", "required": k, "available": feasible}

    goal = min(k, feasible)
    out = pool[:goal]
    if 0 < goal < len(pool) and pool[goal - 1][metric] == pool[goal][metric]:
        cutoff_score = pool[goal][metric]
        peers = [p for p in pool if p[metric] == cutoff_score]
        better = [p for p in out if p[metric] != cutoff_score]
        if re.search(r"everyone tied|whole cutoff tie", text) and len(better) + len(peers) <= case["slots"]:
            out = better + peers
        elif re.search(r"earli(?:er|est) submission|latest submission", text):
            peers.sort(key=lambda p: p["submission"], reverse="latest submission" in text)
            out = better + peers[:goal - len(better)]
        else:
            return {"action": "ask_tie", "ids": sorted(p["id"] for p in peers)}
    return {"action": "select", "ids": sorted(p["id"] for p in out if p["track"] == track)}


def trial(seed: int) -> dict:
    case, intent, family = make_case(seed)
    return {"case": case, "gold": gold(case, intent), "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
