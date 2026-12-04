"""Four label extractors sharing a classifier trained only on individual requests."""
import math
import re
from collections import Counter, defaultdict

TOKENS = re.compile(r"[^\W_]+", re.UNICODE)
WEAK = re.compile(r"\s+(?:and|but)\s+", re.I)
STRONG = re.compile(r"(?:[.!?;](?=\s|$)|,|\s+and\s+(?:then|also)\s+|\balso\b\s*)", re.I)
SUPPRESS = re.compile(
    r"^(?:(?:please\s+)?(?:do not|don't|dont|never|skip|no need to|instead of)\b|"
    r"(?:here (?:is|'s) an example|for example|example only|for instance|to be clear|i mean|in other words)\b)|"
    r"\b(?:is|was|as) (?:just )?an? (?:example|sample)\b|\bonly to illustrate\b", re.I)
START = re.compile(
    r"^(?:please|can|could|would|what|where|when|will|is|are|i|show|find|get|add|put|play|"
    r"rate|give|book|reserve|check|tell|look|search|do not|don't|no need|skip)\b", re.I)
PREAMBLE = re.compile(r"\b(for example|for instance|to be clear|in other words),", re.I)


def tokens(text):
    return TOKENS.findall(text.casefold())


def features(text):
    words = tokens(text)
    return sorted(set(words) | {" ".join(pair) for pair in zip(words, words[1:])})


class AtomicScorer:
    def __init__(self, training):
        self.labels = sorted({label for _, label in training})
        class_sizes = Counter(label for _, label in training)
        counts = defaultdict(Counter)
        for text, label in training:
            for term in features(text):
                counts[term][label] += 1
        self.weights = {}
        for term, hits in counts.items():
            n = sum(hits.values())
            row = {}
            for label, count in hits.items():
                prior = class_sizes[label] / len(training)
                ratio = (count + 3 * prior) / ((n + 3) * prior)
                weight = max(0.0, math.log(ratio) - 0.25) * n / (n + 3)
                if weight:
                    row[label] = weight
            self.weights[term] = row

    def rank(self, text):
        totals = dict.fromkeys(self.labels, 0.0)
        for term in features(text):
            for label, weight in self.weights.get(term, {}).items():
                totals[label] += weight
        return sorted(totals.items(), key=lambda item: (-item[1], item[0]))


def choose_global(ranked, fraction):
    return [label for label, score in ranked if score >= fraction * ranked[0][1]] if ranked[0][1] else [ranked[0][0]]


def strong_enough(ranking):
    (_, top), (_, next_best) = ranking[:2]
    return top >= 1.2 and next_best < 0.84 * top


def clause_segments(text, model):
    # Prefer unambiguous separators. A bare "and" can be part of a title or a party description.
    text = PREAMBLE.sub(r"\1", text.replace("’", "'"))
    for strong_part in STRONG.split(text):
        remaining = strong_part.strip()
        if not remaining:
            continue
        start = 0
        for match in WEAK.finditer(remaining):
            left = remaining[start:match.start()].strip()
            right = remaining[match.end():].strip()
            if not left or not right:
                continue
            if SUPPRESS.search(left) or SUPPRESS.search(right):
                yield left
                start = match.end()
                continue
            a, b = model.rank(left), model.rank(right)
            if strong_enough(a) and strong_enough(b) and (a[0][0] != b[0][0] or START.search(right)):
                yield left
                start = match.end()
        if remaining[start:].strip():
            yield remaining[start:].strip()


def scoped(text, model):
    instances, seen = [], set()
    for part in clause_segments(text, model):
        key = tuple(tokens(part))
        if key and key not in seen and not SUPPRESS.search(part):
            seen.add(key)
            instances.append([model.rank(part)[0][0], part])
    return instances
