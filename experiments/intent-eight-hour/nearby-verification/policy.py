"""A verifier that receives only a question, reordered sentence units and a span reader."""
from collections import Counter
import hashlib
import re
import string

PUNCT = str.maketrans("", "", string.punctuation)


def normalize(s):
    return " ".join(re.sub(r"\b(a|an|the)\b", " ", s.lower().translate(PUNCT)).split())


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def input_key(question, passage):
    return digest(question + "\0" + passage)


def view_texts(units):
    return [" ".join(units), " ".join(reversed(units)), *units]


def read_span(question, units, order, lookup):
    text = " ".join(units[index] for index in order)
    result = lookup(input_key(question, text))
    a, b = result["chars"]
    if not 0 <= a <= b <= len(text):
        raise ValueError("Invalid input-relative span")
    pos = 0
    contained = None
    for index in order:
        end = pos + len(units[index])
        if pos <= a < b <= end:
            contained = index
            break
        pos = end + 1
    predicted = text[a:b]
    return {"text":predicted, "answer":normalize(predicted), "margin":result["margin"],
            "unit":contained}


def decide(question, units, lookup):
    """No source identity, gold, historical output, reference passage or arm enters here."""
    order = tuple(range(len(units)))
    if not order:
        raise ValueError("At least one sentence is required")
    a = read_span(question, units, order, lookup)
    b = read_span(question, units, order[::-1], lookup)
    local = [read_span(question, units, (i,), lookup) for i in order]
    strongest = min(order, key=lambda i: (-local[i]["margin"], digest(units[i]), units[i]))
    votes = Counter(p["answer"] for p in (a,b,local[strongest]) if p["answer"])
    supported = None
    for answer, count in votes.items():
        global_support = [p for p in (a,b) if p["answer"] == answer]
        local_support = [p for p in local if p["answer"] == answer]
        if (count >= 2 and global_support and local_support
                and max(p["margin"] for p in global_support) > -5
                and max(p["margin"] for p in local_support) > 0):
            # With three votes, at most one normalized answer can win a majority.
            supported = global_support[0]
    return {"first":a, "second":b, "strongest_local":local[strongest],
            "candidate":supported, "view_agreement":bool(a["answer"] and a["answer"] == b["answer"]),
            "tie":input_key(question," ".join(units))}


def confidence_order(decisions):
    return sorted(decisions, key=lambda d: (-d["first"]["margin"], d["tie"]))


def fit_coverage(calibration):
    """Fit a margin-and-hash cutoff to candidate coverage without using outcomes."""
    k = sum(d["candidate"] is not None for d in calibration)
    if not k:
        return {"target_count":0, "n":len(calibration), "margin":None, "last_tie":None}
    last = confidence_order(calibration)[k-1]
    return {"target_count":k, "n":len(calibration), "margin":last["first"]["margin"], "last_tie":last["tie"]}


def meets_cutoff(decision, cutoff):
    if cutoff["margin"] is None:
        return False
    score = decision["first"]["margin"]
    return score > cutoff["margin"] or (score == cutoff["margin"] and decision["tie"] <= cutoff["last_tie"])
