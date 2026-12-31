"""Build the authored ASR alternatives and the separate source keys."""
import argparse
import json
import random
from pathlib import Path

NAMES = {
    "development": (("Ferry", "Fairy"), ("Vale", "Veil")),
    "routine": (("Merry", "Mary"), ("Pear", "Pair")),
    "difficult": (("Cedar", "Seeder"), ("Reed", "Read")),
}
COUNTS = {
    "development": ((13, 30), (14, 40)),
    "routine": ((15, 50), (16, 60)),
    "difficult": ((18, 80), (19, 90)),
}
WORDS = dict(zip(
    (13, 30, 14, 40, 15, 50, 16, 60, 18, 80, 19, 90),
    "thirteen thirty fourteen forty fifteen fifty sixteen sixty eighteen eighty nineteen ninety".split(),
))
MIX = {
    "development": (6, 6, 6, 4, 2, 4, 2, 2),
    "routine": (12, 12, 8, 6, 2, 5, 2, 1),
    "difficult": (4, 4, 10, 4, 8, 8, 6, 4),
}
# Symbols represent the true command (T), the one-field rival (R), and
# a second, different one-field rival (S). Weights are authored percentages.
# Varied profiles share a motif. The difficult mix sometimes uses unusually
# concentrated or diffuse hypotheses, even within a known motif.
PROFILES = {
    "clear": ("TTTRR", ((81, 8, 5, 4, 2), (74, 12, 8, 4, 2), (87, 6, 3, 3, 1))),
    "equivalent": ("TTTTT", ((32, 25, 19, 14, 10), (41, 26, 14, 11, 8), (24, 22, 20, 18, 16))),
    "split": ("RTRTR", ((37, 28, 16, 14, 5), (34, 29, 17, 15, 5), (45, 29, 13, 8, 5))),
    "rescued": ("RTTTT", ((24, 22, 21, 18, 15), (28, 23, 18, 17, 14), (23, 22, 20, 18, 17))),
    "mispooled": ("TRRRR", ((24, 22, 21, 18, 15), (28, 23, 18, 17, 14), (23, 22, 20, 18, 17))),
    "correlated": ("RRRRT", ((79, 10, 5, 4, 2), (59, 20, 12, 6, 3), (92, 3, 2, 2, 1))),
    "absent": ("RRRRS", ((76, 11, 6, 5, 2), (49, 27, 12, 8, 4), (86, 7, 3, 2, 2))),
    "two_field": ("TRSRT", ((39, 29, 14, 10, 8), (34, 30, 17, 13, 6), (43, 27, 16, 8, 6))),
}
SEED = 52107


def sentence(record, style, spell):
    allowed, qty, design = record
    quantity = WORDS[qty] if spell else str(qty)
    job = f"{quantity} labels from {design}"
    if style == 0:
        modal = "can" if allowed else "can't"
        return f"You {modal} print {job}."
    if style == 1:
        modal = "may" if allowed else "may not"
        return f"You {modal} print {job}."
    if style == 2:
        verb = "authorize" if allowed else "do not authorize"
        return f"I {verb} printing {job}."
    if style == 3:
        verb = "allowed" if allowed else "prohibited"
        return f"Printing {job} is {verb}."
    modal = "can" if allowed else "cannot"
    return f"For this job, you {modal} print {job}."


def rival(source, field, quantities, designs):
    result = list(source)
    if field == 0:
        result[0] = not source[0]
    elif field == 1:
        result[1] = next(q for q in quantities if q != source[1])
    else:
        result[2] = next(d for d in designs if d != source[2])
    return tuple(result)


def as_record(source):
    return dict(zip(("allowed", "quantity", "design"), source))


def make():
    rng = random.Random(SEED)
    inputs, keys = [], []
    for split, counts in MIX.items():
        kinds = [kind for kind, count in zip(PROFILES, counts) for _ in range(count)]
        rng.shuffle(kinds)
        for kind in kinds:
            designs = rng.choice(NAMES[split])
            quantities = rng.choice(COUNTS[split])
            source = (rng.choice((False, True)), rng.choice(quantities), rng.choice(designs))
            source_words = sentence(source, rng.randrange(5), True)
            first, second = rng.sample(range(3), 2)
            variants = {
                "T": source,
                "R": rival(source, first, quantities, designs),
                "S": rival(source, second, quantities, designs),
            }
            pattern, profiles = PROFILES[kind]
            # Both literal leads occur for close calls and two-field conflicts.
            if kind in ("split", "two_field") and rng.choice((False, True)):
                pattern = pattern.translate(str.maketrans("TR", "RT"))
            weights = rng.choice(profiles if split == "difficult" else profiles[:2])
            styles = rng.sample(range(5), 5)
            alternatives = [
                {"text": sentence(variants[symbol], style, rng.choice((False, True))), "weight": weight}
                for symbol, style, weight in zip(pattern, styles, weights)
            ]
            case_id = f"d{rng.getrandbits(48):012x}"
            inputs.append({"id": case_id, "alternatives": alternatives})
            keys.append({"id": case_id, "split": split, "condition": kind,
                         "source": source_words, "intent": as_record(source)})
    rng.shuffle(inputs)
    rng.shuffle(keys)
    return inputs, keys


def serialize(rows):
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    for filename, rows in zip(("packets.jsonl", "keys.jsonl"), make()):
        path = root / filename
        encoded = serialize(rows)
        if args.verify:
            if path.read_text() != encoded:
                raise SystemExit(f"Changed input: {filename}")
        else:
            path.write_text(encoded)
    if args.verify:
        print("128 authored packets and source keys reproduced")


if __name__ == "__main__":
    main()
