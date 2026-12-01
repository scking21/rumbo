"""Compare policies given only weighted transcript strings and a fixed grammar."""
import re
from collections import Counter
from dataclasses import asdict, dataclass

NUMBER_WORDS = {
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "eighteen": 18, "nineteen": 19, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "eighty": 80, "ninety": 90,
}
JOB = r"(?P<quantity>[a-z]+|[0-9]+) labels from (?P<design>[a-z]+)"
GRAMMAR = [
    (rf"(?:for this job, )?you (can|may) print {JOB}", True),
    (rf"(?:for this job, )?you (can't|cannot|may not) print {JOB}", False),
    (rf"i authorize printing {JOB}", True),
    (rf"i do not authorize printing {JOB}", False),
    (rf"printing {JOB} is allowed", True),
    (rf"printing {JOB} is prohibited", False),
]


@dataclass(frozen=True)
class Intent:
    allowed: bool
    quantity: int
    design: str

    def describe(self):
        permission = "Permit" if self.allowed else "Prohibit"
        return f"{permission} printing {self.quantity} labels from {self.design}"


def parse(text):
    text = text.strip().casefold().rstrip(".").replace("’", "'")
    for pattern, allowed in GRAMMAR:
        match = re.fullmatch(pattern, text)
        if match:
            word = match["quantity"]
            quantity = int(word) if word.isdecimal() else NUMBER_WORDS.get(word)
            if quantity:
                return Intent(allowed, quantity, match["design"].title())
    return None


def repeat():
    return {"kind": "repeat", "text": "Please repeat the permission, quantity and design."}


def focus(readings):
    if None in readings or len(readings) < 2:
        return repeat()
    options = sorted(readings, key=lambda reading: reading.describe())
    varying = []
    for field in ("allowed", "quantity", "design"):
        if len({getattr(option, field) for option in options}) > 1:
            varying.append("permission" if field == "allowed" else field)
    descriptions = " / ".join(option.describe() for option in options)
    return {"kind": "focused", "fields": varying, "options": [asdict(item) for item in options],
            "text": f"Please clarify the {' and '.join(varying)}. Which did you mean? {descriptions}?"}


def propose(alternatives, arm, threshold=75):
    weights = [alt["weight"] for alt in alternatives]
    if sum(weights) != 100 or any(w <= 0 for w in weights) or weights != sorted(weights, reverse=True):
        raise ValueError("weights must be positive descending percentages summing to 100")
    if arm == "pooled":
        support = Counter()
        for alt in alternatives:
            support[parse(alt["text"])] += alt["weight"]
        reading, mass = support.most_common(1)[0]
        if reading is None or mass < threshold:
            return focus(support)
    elif arm in ("leading", "confidence"):
        first = alternatives[0]
        reading = parse(first["text"])
        if reading is None or (arm == "confidence" and first["weight"] < threshold):
            return repeat()
    else:
        raise ValueError(arm)
    return {"kind": "record", "intent": asdict(reading), "text": reading.describe() + "."}
