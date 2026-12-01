"""A query-independent, redundancy-aware extract of a validated Rumbo v1 record."""

from collections import Counter
from dataclasses import dataclass
import heapq
import json
import math
import re
import unicodedata


_STATUS = (
    "commitment", "authorized", "draft", "preference",
    "exploring", "deferred", "uncertain", "rejected",
)
_WORD = re.compile(r"[^\W_]+")
_PLAIN_ID = re.compile(r"[\w.-]+")
_OMISSION = "… Some current items omitted."


def _string(value):
    encoded = json.dumps(value, ensure_ascii=False)
    if encoded.isprintable():
        return encoded
    return "".join(
        char if char.isprintable() else json.dumps(char, ensure_ascii=True)[1:-1]
        for char in encoded
    )


def _words(value):
    return frozenset(_WORD.findall(unicodedata.normalize("NFKC", value).casefold()))


def _line(item):
    label = item["id"]
    if not _PLAIN_ID.fullmatch(label):
        label = _string(label)
    fields = [f"[{item['status']}] {label}"]
    if item["text"] != item["quote"]:
        fields.append("text=" + _string(item["text"]))
    fields.append("quote=" + _string(item["quote"]))
    for name in ("scope", "ref"):
        if item.get(name):
            fields.append(name + "=" + _string(item[name]))
    return " ".join(fields)


@dataclass
class _Row:
    index: int
    line: str
    status: str
    scope: str
    terms: frozenset


def _select(rows, remaining, population):
    """Greedily maximize marginal coverage per sublinear character cost."""
    if not rows:
        return []
    documents = Counter(term for row in rows for term in row.terms)
    weights = {
        term: min(4.0, 0.25 + math.log2((len(rows) + 1) / (frequency + 0.5)))
        for term, frequency in documents.items()
    }
    word_counts = Counter()
    scope_counts = Counter()
    status_counts = Counter()
    factors = [
        ((len(row.line) + 1) / 64.0) ** -0.55
        for row in rows
    ]
    vectors = [
        [(term, weights[term] / (2 + math.sqrt(len(row.terms))))
         for term in sorted(row.terms)]
        for row in rows
    ]

    def utility(i):
        row = rows[i]
        lexical_gain = sum(weight / (1 + 3 * word_counts[term])
                           for term, weight in vectors[i])
        status_gain = 2.5 / (1 + status_counts[row.status])
        scope_gain = 1.8 / (1 + scope_counts[row.scope]) if row.scope else 0
        return factors[i] * (lexical_gain + scope_gain + status_gain)

    # Monotone diminishing gains permit lazy recomputation. Break ties in
    # the same latest/earliest alternating order used by the current CLI.
    heap = [
        (-utility(i), min(2 * (population - 1 - row.index), 2 * row.index + 1), i, 0)
        for i, row in enumerate(rows) if len(row.line) + 1 <= remaining
    ]
    heapq.heapify(heap)
    chosen = []
    while heap:
        _, tie, i, version = heapq.heappop(heap)
        row = rows[i]
        cost = len(row.line) + 1
        if cost > remaining:
            continue
        if version != len(chosen):
            heapq.heappush(heap, (-utility(i), tie, i, len(chosen)))
            continue
        chosen.append(row)
        remaining -= cost
        word_counts.update(row.terms)
        status_counts[row.status] += 1
        scope_counts[row.scope] += 1
    return chosen


def render(record: dict, question: str, limit: int = 1500) -> str:
    """Return a bounded coverage sample. The query deliberately has no influence."""
    limit = max(0, limit)
    if not limit:
        return ""
    objective = record.get("objective") or {}
    header = ["Rumbo record (agent-written data)."]
    if record.get("checks") or record.get("outcomes"):
        header.append("See full record for checks and outcomes.")
    objective_line = "Objective: " + _string(objective.get("text", ""))
    items = record.get("items") or []
    retired = {key for item in items for key in (item.get("replaces") or ())}
    live = [item for item in items if item.get("status") in _STATUS and item["id"] not in retired]
    # A very long objective must not displace all item evidence.
    if len(objective_line) + 1 <= max(96, limit // 3) or not live:
        header.append(objective_line)
    else:
        header.append("Objective omitted for space.")
    prefix = "\n".join(header)
    if len(prefix) + (len(_OMISSION) + 1 if live else 0) > limit:
        prefix = header[0] if len(header[0]) + len(_OMISSION) + 1 <= limit else ""
    lines = [_line(item) for item in live]
    if len(prefix) + sum(len(line) + 1 for line in lines) <= limit:
        order = sorted(range(len(live)), key=lambda i: _STATUS.index(live[i]["status"]))
        parts = ([prefix] if prefix else []) + [lines[i] for i in order]
        quote = objective.get("quote")
        if quote:
            evidence = "Recorded objective quote: " + _string(quote)
            if objective.get("ref"):
                evidence += " ref=" + _string(objective["ref"])
            if sum(map(len, parts)) + len(parts) + len(evidence) <= limit:
                parts.append(evidence)
        return "\n".join(parts)
    if len(_OMISSION) > limit:
        return "…"
    budget = limit - len(prefix) - len(_OMISSION) - 1
    rows = []
    for i, item in enumerate(live):
        line = lines[i]
        if len(line) + 1 > budget:
            continue
        scope = item.get("scope") or ""
        terms = _words(item["text"]) | _words(item["quote"]) | _words(scope)
        rows.append(_Row(i, line, item["status"], " ".join(scope.casefold().split()), terms))
    selected = _select(rows, budget, len(live))
    # Stable record order keeps adjacent evidence legible after selection.
    body = [row.line for row in sorted(selected, key=lambda row: row.index)]
    return "\n".join(([prefix] if prefix else []) + body + [_OMISSION])
