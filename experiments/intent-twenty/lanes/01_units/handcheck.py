"""Hand-adjudicated reader checks, independent of the random case generator."""
from experiment import baseline, candidate

# The last four rows use unseen transfer phrasing, including a scope omitted
# from the extension's lexicon and a negated strict comparison.
FIXTURES = [
    ("decimal equality", ["Keep the whole transfer at most 1 MB."], [400000, 600000], "release"),
    ("binary equality", ["Keep each file below 1 MiB."], [1048576, 1], "hold"),
    ("between units", ["Allow each attachment up to 1 MB."], [1024000, 1], "hold"),
    ("decimal fraction", ["Hold if the total exceeds 0.5 KiB."], [256, 256], "release"),
    ("ambiguous scope splits", ["Accept up to 1 kB."], [650, 600], "clarify"),
    ("ambiguous scope agrees", ["Accept only under 1 kB."], [450, 400], "release"),
    ("bare prefix splits", ["Allow the total up to 1 M."], [1010000, 2], "clarify"),
    ("bare prefix agrees", ["Allow the total up to 1 M."], [900000, 2], "release"),
    ("decisive conjunction", ["Accept up to 1 kB.", "Keep each file below 500 B."], [550, 650], "hold"),
    ("combined limits", ["Allow the total up to 1 MiB.", "Keep any one file below 512 KiB."], [524288, 1200], "hold"),
    ("adverse trigger", ["Hold the whole shipment when it reaches 1 MB."], [400000, 600000], "hold"),
    ("unseen aggregation", ["The sum of the attachments must be less than 2 kB."], [1500, 1000], "hold"),
    ("negated strict", ["There is no need for each file to be under 2 kB; equality is acceptable."], [2000, 350], "release"),
    ("unseen threshold verb", ["Flag a single part once it hits 2 kB."], [2000, 350], "hold"),
]


def score():
    totals = [0, 0]
    for name, conditions, sizes, gold in FIXTURES:
        case = {"conditions": conditions, "manifest": [{"bytes": size} for size in sizes]}
        guesses = [baseline(case), candidate(case)]
        totals = [n + (answer == gold) for n, answer in zip(totals, guesses)]
        print(name, gold, *guesses, sep=" | ")
    return totals


if __name__ == "__main__":
    print("Correct (baseline, candidate):", score())
