"""Research renderer: reserve one full source quote inside the genuine view's envelope."""
from collections import Counter
import json
import math
import re
import unicodedata

TRUNCATED = "…(truncated)"
STATUS = ("commitment", "authorized", "draft", "preference", "exploring",
          "deferred", "uncertain", "rejected")
COMMON = set("""a an as at be been by do for from had has have if in into is it its
of on one or our that the their then they this to today todays up use we when which
with work you your apply current desk handle instruction instructions latest make
record rule rules shift should task tasks""".split())

def tokens(value):
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold())
    return {w[:-1] if len(w)>4 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if w not in COMMON}

def escape(value):
    encoded = json.dumps(value, ensure_ascii=False)
    return "".join(c if c.isprintable() else json.dumps(c, ensure_ascii=True)[1:-1] for c in encoded)

def field(value):
    return value if value.isprintable() else escape(value)

def descriptor(item):
    label = item["id"] if re.fullmatch(r"[\w.-]+",item["id"]) else escape(item["id"])
    line = f"[{item['status']}] {label} {field(item['text'])}"
    if item.get("scope"):
        line += f" (scope: {field(item['scope'])})"
    return label, line

def render(record, baseline):
    """Inputs are exactly the record and its genuine bounded view. No request or key."""
    original = baseline.splitlines()
    if not any(TRUNCATED in line for line in original):
        return baseline
    replaced = {old for it in record["items"] for old in it.get("replaces", [])}
    rows = [it for it in record["items"] if it["status"] in STATUS and it["id"] not in replaced]
    if not rows:
        return baseline
    # Require a complete genuine header followed by at least one emitted item.
    first_row = next((n for n,line in enumerate(original) if any(line.startswith(f"[{s}] ") for s in STATUS)), None)
    if first_row is None:
        return baseline
    header = original[:first_row]
    texts = [tokens(it["scope"]+" "+it["text"]) if it.get("scope") else tokens(it["text"]) for it in rows]
    quotes = [tokens(it["quote"]) for it in rows]
    document_frequency = Counter(token for desc,quote in zip(texts,quotes) for token in (desc | quote))
    weight = {w:1+math.log((1+len(rows))/(1+freq)) for w,freq in document_frequency.items()}
    objective = record["objective"]["text"]
    focus = re.split(r"\b(?:and|then|while|also)\b|[;.!?]", objective, maxsplit=1, flags=re.I)[0]
    def relevance(i, query):
        return sum(weight[w] for w in sorted(query & texts[i])) + .35*sum(
            weight[w] for w in sorted((query & quotes[i])-texts[i]))
    complete, first = tokens(objective), tokens(focus)
    def authority(i):
        return -STATUS.index(rows[i]["status"])
    lead = max(range(len(rows)), key=lambda i: (
        2*relevance(i,first)+relevance(i,complete), authority(i), i))
    labels, lines = zip(*(descriptor(it) for it in rows))
    quote_line = f"Recorded quote {labels[lead]}: {escape(rows[lead]['quote'])}"
    # Use the actual baseline length as an equally strict secondary cap, including framing.
    parts = header+[lines[lead],quote_line]
    trailer = original[-1]
    def compose():
        return "\n".join(parts)+TRUNCATED+"\n"+trailer+"\n"
    if len(compose())>len(baseline):
        return baseline
    selected={lead}
    ranked=sorted(range(len(rows)), key=lambda i: (
        relevance(i,complete), authority(i), i), reverse=True)
    def add(i):
        if i not in selected:
            parts.append(lines[i])
            if len(compose())<=len(baseline):
                selected.add(i)
            else:
                parts.pop()
    # Priority to a scope-complete adjacent duty, then representation across live statuses.
    for i in ranked:
        if i != lead and relevance(i,complete)>0:
            add(i)
            break
    for status in STATUS:
        if not any(rows[i]["status"]==status for i in selected):
            best=next((i for i in ranked if rows[i]["status"]==status),None)
            if best is not None:
                add(best)
    # Preserve other complete lines in genuine displayed order before unseen candidates.
    by_line = {line:i for i,line in enumerate(lines)}
    for line in original[first_row:-1]:
        i = by_line.get(line.removesuffix(TRUNCATED))
        if i is not None:
            add(i)
    for i in ranked:
        add(i)
    return compose()
