"""Question-focused handoff body for a validated Rumbo record (standard library only)."""
from collections import Counter
from decimal import Decimal, localcontext
from itertools import zip_longest
import json
from math import log1p
import re
import unicodedata


# Relations in questions that can be matched to the record's declared decision states.
STATUS_CUES = {
    "authorized": "authorize authorized authorization approve approved permission permit permitted trial test try",
    "commitment": "commit committed confirm confirmed choose chose chosen select selected finalize finalized",
    "rejected": "reject rejected restriction exclude excluded avoid refuse refused prohibit prohibited ban banned veto",
    "preference": "prefer preferred preference like rather",
    "draft": "draft drafted sketch preliminary",
    "exploring": "explore exploring consider considering",
    "deferred": "defer deferred postpone postponed",
    "uncertain": "uncertain unclear ambiguity unknown unresolved",
}
STATUS_ORDER = ("commitment", "authorized", "draft", "preference", "exploring", "deferred", "uncertain", "rejected")
STOP = set(("a an the of in on as at by for to from into and or with was were am is are be been "
            "i you we me my our us they their this that these those it its which how what when where why "
            "who whom whose do does did have has had would could should can will say said about give "
            "tell please decision decide decided record recorded").split())
OMITTED = "…(omitted)"


def _tokens(text):
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text.casefold()), re.UNICODE)
    result = []
    for word in words:
        if word in STOP:
            continue
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        result.append(word)
    return result


def _features(text):
    words = _tokens(text)
    # The tuple keys distinguish a word, a consecutive word pair and a character fragment.
    features = {(1, word) for word in words}
    features.update((2, a, b) for a, b in zip(words, words[1:]))
    for word in words:
        if len(word) >= 5:
            features.update((3, word[i:i + 4]) for i in range(len(word) - 3))
    return features


def _current(entries):
    retired = {key for entry in entries for key in entry.get("replaces", [])}
    return [entry for entry in entries if entry["id"] not in retired and entry.get("status") != "done"
            and entry.get("dropped_by") is None]


def _alternating(items):
    groups = []
    for status in STATUS_ORDER:
        indices = [i for i, item in enumerate(items) if item["status"] == status]
        ordered = []
        for start in range((len(indices) + 1) // 2):
            end = len(indices) - 1 - start
            ordered.append(indices[end])
            if start < end:
                ordered.append(indices[start])
        groups.append(ordered)
    return [i for row in zip_longest(*groups) for i in row if i is not None]


def _rank(items, question):
    query = _features(question)
    qwords = set(_tokens(question))
    docs, df = [], Counter()
    for item in items:
        weights = {}
        # Repeated wording and repeated quotes are a single piece of lexical evidence.
        for field, weight in (("quote", 1.0), ("text", 1.05), ("scope", 1.15), ("id", 1.25)):
            for feature in _features(item.get(field, "")) & query:
                weights[feature] = max(weight, weights.get(feature, 0.0))
        df.update(weights.keys())
        docs.append(weights)
    kinds = {k for k, words in STATUS_CUES.items() if qwords.intersection(_tokens(words))}
    if {"rule", "out"} <= qwords or {"ruled", "out"} <= qwords:
        kinds.add("rejected")
    characteristic = {1: 1.0, 2: 1.6, 3: 0.12}
    weight = {f: characteristic[f[0]] * log1p((len(items) - n + 0.5) / (n + 0.5))
              for f, n in df.items()}
    scores = [sum(v * weight[f] for f, v in sorted(d.items())) +
              (0.6 if item["status"] in kinds else 0) for item, d in zip(items, docs)]
    fallback = _alternating(items)
    return [(i, scores[i]) for i in sorted(fallback, key=lambda i: -scores[i])]


def _quoted(value):
    encoded = json.dumps(value, ensure_ascii=False)
    return "".join(c if c.isprintable() else json.dumps(c)[1:-1] for c in encoded)


def _field(value):
    return value if value and value.isprintable() else _quoted(value)


def _clock(total):
    days, minutes = divmod(total, 1440)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}" + (f" (+{days}d)" if days else "")


def _check_line(check):
    """Summarize recorded check inputs. Arithmetic concerns those inputs only."""
    kind = check["kind"]
    label = _field(check.get("label") or kind)
    prefix = "Recorded check %s %s" % (_field(check["id"]), label)
    if kind == "within_budget":
        # Sum by common decimal exponent after exact integer products, avoiding rounding.
        def parts(value):
            n, d = Decimal(str(value)).as_integer_ratio()
            return n, d
        from fractions import Fraction
        amounts = [Fraction(*parts(a["unit"])) * Fraction(*parts(a["quantity"])) if isinstance(a, dict)
                   else Fraction(*parts(a)) for a in check["amounts"]]
        cap = Fraction(*parts(check["total_cap"]))
        def show(n):
            with localcontext() as ctx:
                ctx.prec = len(str(abs(n.numerator))) + len(str(n.denominator)) + 2
                return format(Decimal(n.numerator) / Decimal(n.denominator), "f")
        total = sum(amounts)
        line = f"{prefix}: total {show(total)}, total_cap {show(cap)}"
        if total > cap:
            line += f", exceeds total_cap by {show(total-cap)}"
        if check.get("item_cap") is not None:
            item_cap = Fraction(*parts(check["item_cap"]))
            line += f", item_cap {show(item_cap)}"
            excess = [show(a) for a in amounts if a > item_cap]
            if excess:
                line += ", exceeds item_cap: " + ", ".join(excess)
        return line
    if kind == "fits_window":
        def minute(clock):
            hour, minutes = map(int, clock.split(":"))
            return 60 * hour + minutes
        end = minute(check["end"]) + 1440 * bool(check.get("end_next_day"))
        duration = sum(check["segments_min"])
        finish = minute(check["start"]) + duration
        line = f"{prefix}: {check['start']} + {duration} min ends {_clock(finish)}, window ends {_clock(end)}"
        if finish > end:
            line += f", {finish-end} min after close"
        return line
    if kind == "before":
        return f"{prefix}: {check['first']} on or before {check['second']}" + (
            " (dates conflict within the same year)" if check['first'] > check['second'] else "")
    return prefix


def render(record: dict, question: str, limit: int = 1500) -> str:
    """Bounded, deterministic evidence view. Returns the body without CLI wrappers."""
    limit = max(0, limit)
    items = _current(record.get("items") or [])
    order = _rank(items, question)
    objective = record.get("objective") or {}
    header = [_check_line(c) for c in _current(record.get("checks") or [])]
    if objective.get("text"):
        header.append("Objective: " + _field(objective['text']))
    rows, quotes = {}, {}
    for i, _ in order:
        item = items[i]
        label = item["id"] if re.fullmatch(r"[\w.-]+", item["id"]) else _quoted(item["id"])
        rows[i] = f"[{item['status']}] {label} {_field(item['text'])}"
        if item.get("scope"):
            rows[i] += " (scope: %s)" % _field(item["scope"])
        if item.get("quote"):
            quotes[i] = f"Recorded quote {label}: {_quoted(item['quote'])}"
    objquote = "Recorded objective quote: " + _quoted(objective['quote']) if objective.get("quote") else None
    count = len(header) + len(rows) + len(quotes) + bool(objquote)
    size = sum(map(len, header)) + sum(map(len, rows.values())) + sum(map(len, quotes.values())) + len(objquote or "") + max(0, count - 1)
    clipped = size > limit
    if clipped and limit < len(OMITTED):
        return "…" if limit else ""
    remaining = limit - (len(OMITTED) + 1 if clipped else 0)
    lines = []
    def add(line):
        nonlocal remaining
        length = len(line) + bool(lines)
        if length > remaining:
            return False
        remaining -= length
        lines.append(line)
        return True
    for line in header:
        add(line)
    shown = set()
    shown_quotes = set()
    # Give each competitive lexical hit a whole decision row before its quotes compete for space.
    top_score = order[0][1] if order else 0
    for i, score in order:
        if top_score <= 0 or score < max(0.61, top_score * 0.45):
            break
        if add(rows[i]):
            shown.add(i)
    for i, _ in order:
        if i in shown and i in quotes and add(quotes[i]):
            shown_quotes.add(i)
    for i, _ in order:
        if i not in shown and add(rows[i]):
            shown.add(i)
    for i, _ in order:
        if i in shown and i in quotes and i not in shown_quotes:
            add(quotes[i])
    if objquote:
        add(objquote)
    if clipped:
        lines.append(OMITTED)
    return "\n".join(lines)
