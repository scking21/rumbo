"""Research simulation. The retrieval functions receive no evaluation keys or case identifiers."""
import hashlib
import json


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def transcript_refs(turns):
    """Synthesize a receipt at every event, with a second binding to this complete archive."""
    chain = digest("context-window-v1")
    archive = digest(turns)
    refs = []
    for position, turn in enumerate(turns):
        chain = digest([chain, position, turn["role"], turn["text"]])
        refs.append({"archive": archive, "position": position, "prefix": chain})
    return refs


def records(turns):
    refs = transcript_refs(turns)
    return [(i, {"source_quote": t["text"]}, refs[i]) for i, t in enumerate(turns)
            if t["role"] == "user" and 1 <= len(t["text"].split()) <= 8]


METHODS = {
    "record": ("none", 0),
    "first_quote": ("first", 0),
    "last_quote": ("last", 0),
    "first_previous_1": ("first", 1),
    "last_previous_1": ("last", 1),
    "unique_previous_1": ("unique", 1),
    "verified_quote": ("verified", 0),
    "verified_previous_1": ("verified", 1),
    "verified_previous_3": ("verified", 3),
}


def retrieve(turns, record, method, reference=None):
    policy, previous = METHODS[method]
    quote = record["source_quote"]
    output = dict(record=record, anchor=None, positions=[], excerpt=[], fallback=None)
    if policy == "none":
        return output
    if policy == "verified":
        pos = (reference or {}).get("position")
        if type(pos) is not int or not 0 <= pos < len(turns) or reference != transcript_refs(turns)[pos]:
            output["fallback"] = "reference_missing_or_invalid"
            return output
        if turns[pos]["role"] != "user" or turns[pos]["text"] != quote:
            output["fallback"] = "reference_quote_mismatch"
            return output
    else:
        matches = [i for i, t in enumerate(turns) if t["role"] == "user" and quote in t["text"]]
        if not matches or (policy == "unique" and len(matches) > 1):
            output["fallback"] = "ambiguous_quote" if matches else "quote_absent"
            return output
        pos = matches[-1] if policy == "last" else matches[0]
    output["anchor"] = pos
    output["positions"] = list(range(max(0, pos - previous), pos + 1))
    output["excerpt"] = [turns[i] for i in output["positions"]]
    return output
