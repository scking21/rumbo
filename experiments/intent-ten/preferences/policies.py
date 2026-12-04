"""Raw-text reader and three shortlist policies. Uses only the Python standard library."""
import itertools
import re


def words(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def read_intent(card):
    schema = card["catalogue"]
    text = words(card["user"])
    mentions = []
    for column in schema["features"]:
        match = re.search(r"\b" + re.escape(words(column)) + r"\b", text)
        if match:
            mentions.append((match.start(), column))
    mentions.sort()
    if not mentions:
        return None
    if re.search(r"\b(if none|if nothing|if no|failing that|as a fallback|as a last resort|shortlist is empty)\b", text):
        mode = "exception"
    elif re.search(r"\b(tiebreaker|tie breaker|tie break|ties|tied|equal scores|otherwise equal)\b", text):
        mode = "tie"
    elif re.search(r"\b(must|required|require|non negotiable|only consider|rule out|no exceptions|mandatory)\b", text):
        mode = "must"
    else:
        return None
    if mode == "exception" and len(mentions) < 2:
        return None
    direction = set()
    for sentence in re.split(r"[.!?;]", card["user"]):
        segment = words(sentence)
        if words(schema["rating"]) not in segment:
            continue
        if re.search(r"\b(higher|highest|maximize|larger|greatest|more is better)\b", segment):
            direction.add("high")
        if re.search(r"\b(lower|lowest|minimize|smaller|least|less is better)\b", segment):
            direction.add("low")
    if len(direction) != 1:
        return None
    return (mode, mentions[0][1], mentions[1][1] if mode == "exception" else None,
            direction.pop())


def ranks(plan, rating, intent):
    mode, focus, alternate, direction = intent
    quality = plan[rating] if direction == "high" else 100 - plan[rating]
    columns = [focus] + ([alternate] if alternate else [])
    values = [[False, True] if plan[col] is None else [plan[col]] for col in columns]
    for state in itertools.product(*values):
        if mode == "must":
            yield (1, quality, 0) if state[0] else (0, quality, 0)
        elif mode == "tie":
            yield (1, quality, int(state[0]))
        else:
            tier = 2 if state[0] else int(state[1])
            yield (tier, quality, 0)


def decide(card, method, intent, credit=50):
    if intent is None:
        return "ASK_USER"
    ranges = {}
    expected = {}
    for plan in card["options"]:
        code = plan["code"]
        possibilities = list(ranks(plan, card["catalogue"]["rating"], intent))
        ranges[code] = min(possibilities), max(possibilities)
        expected[code] = sum(tier * credit + quality + tie / 4
                             for tier, quality, tie in possibilities) / len(possibilities)
    if all(high[0] == 0 for low, high in ranges.values()):
        return "NO_MATCH"
    codes = sorted(ranges)
    if method == "weighted":
        return max(codes, key=expected.get)
    if method == "feasible_first":
        confirmed = [code for code in codes if ranges[code][0][0] > 0]
        if not confirmed:
            return "VERIFY"
        return max(confirmed, key=lambda code: ranges[code][0])
    if method != "bounds":
        raise ValueError(method)
    for code in codes:
        low = ranges[code][0]
        if low[0] == 0:
            continue
        if all(code == other or low > high or (low == high and code < other)
               for other, (_, high) in ranges.items()):
            return code
    return "VERIFY"
