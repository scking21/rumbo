"""Render role-attributed evidence from a supplied dialogue. No I/O or model calls."""
import json
import math
import re
from collections import Counter

STOP = set("""a an the who what how which have has had is was are were does do did
    about after before can should would we i us it on at in from of to for
    with and as by or our my me their they this that those these you your
    agreed decide decided decision next give tell put please say said""".split())
META_FLAGS = ("isMeta", "isCompactSummary", "promptRewritten")
PREFIX = re.compile(r"\s*<(system-reminder|ci-monitor-event|create-pr-command|local-command-stdout)(?=[\s>])[^<>]*>")
SOURCE_HEADER = "Supplied dialogue. Check claims of agreement against the user's wording."
FALLBACK_HEADER = "Dialogue unavailable. Entries below are recorder claims and quotes with unverified attribution."
SOURCE_GAP = "[Dialogue incomplete here. Consult the full source for omitted turns.]"
RECORD_GAP = "[Record entries omitted.]"


def encode(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return "".join(ch if ch.isprintable() else json.dumps(ch)[1:-1] for ch in encoded)


def text_parts(content, role):
    if isinstance(content, str):
        return [content]
    if isinstance(content, list):
        return [b["text"] for b in content if isinstance(b, dict)
                and b.get("type") in {"text", "input_text" if role == "user" else "output_text"}
                and isinstance(b.get("text"), str)]
    return []


def human_text(part):
    while True:
        match = PREFIX.match(part)
        if not match:
            return part
        tag = "</" + match[1] + ">"
        end = part.find(tag, match.end())
        if end < 0:
            return ""
        part = part[end + len(tag):]


def extract(turns):
    if isinstance(turns, dict):
        turns = turns.get("turns", [])
    if not isinstance(turns, (list, tuple)):
        return []
    entries = []
    for index, turn in enumerate(turns, 1):
        if not isinstance(turn, dict) or any(turn.get(flag) for flag in META_FLAGS) or "toolUseResult" in turn:
            continue
        message = turn.get("message", turn)
        if not isinstance(message, dict):
            continue
        role = message.get("role", turn.get("type"))
        if role not in ("user", "assistant") or any(turn.get(k, role) != role for k in ("role", "type")):
            continue
        if any(message.get(flag) for flag in META_FLAGS) or "toolUseResult" in message:
            continue
        if role == "user" and any("origin" in obj and (not isinstance(obj["origin"], dict)
                                  or obj["origin"].get("kind") != "human") for obj in (turn, message)):
            continue
        parts = text_parts(message.get("content"), role)
        if role == "user":
            parts = [human_text(part) for part in parts]
        words = "\n".join(p for p in parts if p.strip())
        if words:
            entries.append((index, role, words))
    return entries


def terms(text):
    words = re.findall(r"[^\W_]+", str(text).casefold())
    out = set()
    for w in words:
        if w not in STOP:
            out.add(w)
            for end in ("ing", "ies", "ed", "s"):
                if w.endswith(end) and len(w) - len(end) >= 3:
                    root = w[:-len(end)]
                    if end == "ies":
                        root += "y"
                    if end in ("ed", "ing") and root[-1] == root[-2]:
                        root = root[:-1]
                    out.add(root)
                    break
    return out


def rank(query, docs):
    vocab = [terms(doc) for doc in docs]
    freq = Counter(term for doc in vocab for term in doc)
    query_terms = terms(query)
    return [sum(1 + math.log((len(docs) + 1) / (freq[t] + 1))
                for t in sorted(query_terms & doc)) for doc in vocab]


def rows_from(record):
    items = [item for item in record.get("items", []) if isinstance(item, dict)]
    replaced = {key for item in items for key in (item.get("replaces") or []) if isinstance(key, str)}
    rows = []
    for item in items:
        if item.get("id") in replaced or item.get("status") == "done":
            continue
        data = {k: item[k] for k in ("id", "status", "text", "scope", "quote") if k in item}
        if data:
            rows.append(("Item", data))
    for check in record.get("checks", []):
        if isinstance(check, dict) and not any(ref in replaced for ref in check.get("refs", [])):
            rows.append(("Check", check))
    obj = record.get("objective")
    if obj:
        rows.append(("Objective", obj))
    return rows


def document_text(data):
    if isinstance(data, dict):
        return " ".join(str(data.get(k, "")) for k in ("label", "scope", "text", "quote"))
    return str(data)


def tiny(message, limit):
    if len(message) <= limit:
        return message
    marker = "Insufficient room for evidence."
    if len(marker) <= limit:
        return marker
    return "…" if limit else ""


def record_view(rows, question, limit):
    if not rows:
        return tiny("No dialogue or record evidence supplied.", limit)
    lines = [kind + " " + encode(data) for kind, data in rows]
    scores = rank(question, [document_text(data) for _, data in rows])
    order = sorted(range(len(rows)), key=lambda n: (-scores[n], n))
    out = [FALLBACK_HEADER]
    if len(FALLBACK_HEADER) + sum(len(row) + 1 for row in lines) <= limit:
        return "\n".join(out + [lines[n] for n in order])
    remaining = limit - len(FALLBACK_HEADER) - len(RECORD_GAP) - 1
    for n in order:
        cost = len(lines[n]) + 1
        if cost <= remaining:
            out.append(lines[n])
            remaining -= cost
    return tiny("\n".join(out + [RECORD_GAP]), limit)


def render(record, question, limit=1500, *, turns=None):
    """Return complete attributed turns, or explicitly unverified record evidence."""
    limit = max(0, int(limit))
    entries = extract(turns)
    rows = rows_from(record or {})
    if not entries:
        return record_view(rows, question, limit)
    header = SOURCE_HEADER if any(r == "user" for _, r, _ in entries) else "Only assistant turns supplied. User agreement is unverified."
    lines = [f"{index} {role}: " + encode(words) for index, role, words in entries]
    all_lines = "\n".join([header, *lines])
    if len(all_lines) <= limit:
        return all_lines

    # At a tight budget, retrieve a topical turn with the immediately adjoining exchange.
    # Match record fields to a question only to locate its quoted turn, never to invent one.
    source_texts = [words for _, _, words in entries]
    scores = rank(question, source_texts)
    row_scores = rank(question, [document_text(data) for _, data in rows])
    for (_, data), score in zip(rows, row_scores):
        quote = data.get("quote") if isinstance(data, dict) else None
        if score and isinstance(quote, str) and quote.strip():
            for i, (_, role, words) in enumerate(entries):
                if role == "user" and quote in words:
                    scores[i] = max(scores[i], score)
    n = len(entries)
    remaining = limit - len(header) - len(SOURCE_GAP) - 1
    selected = set()
    costs = [len(line) + 1 for line in lines]
    # Prefer complete local exchanges. Atomic selection avoids showing an ambiguous
    # bare assent without its proposal wherever both fit.
    packages = []
    for i, (_, role, _) in enumerate(entries):
        if role == "assistant":
            indexes = range(max(0, i - 1), min(n, i + 2))
        else:
            indexes = range(max(0, i - 1), i + 1)
        ix = tuple(indexes)
        evidence = max(scores[j] for j in ix) + 0.32 * sum(scores[j] for j in ix)
        packages.append((evidence, i, ix))
    for score, _, indexes in sorted(packages, reverse=True):
        added = [j for j in indexes if j not in selected]
        needed = sum(costs[j] for j in added)
        if needed <= remaining:
            selected.update(added)
            remaining -= needed
    for i in sorted(range(n), key=lambda i: (scores[i], i), reverse=True):
        if i not in selected and costs[i] <= remaining:
            selected.add(i)
            remaining -= costs[i]
    return tiny("\n".join([header, *[lines[j] for j in sorted(selected)], SOURCE_GAP]), limit)
