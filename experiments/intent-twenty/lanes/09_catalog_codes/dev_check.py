"""Hand-authored development cases plus the reproducible development seed sweep."""

from collections import Counter
from experiment import RULES, baseline, candidate, trial

ROWS = [
    {"model": "ZY-4182", "revision": "B", "port": "USB", "width_mm": 24, "seal": 44},
    {"model": "ZY-4183", "revision": "A", "port": "Ethernet", "width_mm": 62, "seal": 31},
    {"model": "ZY-4182", "revision": "C", "port": "Wi-Fi", "width_mm": 36, "seal": 28},
]
CLARIFY = {"action": "clarify"}
ETHERNET = {"action": "identify", "model": "ZY-4183", "revision": "A"}
WIFI = {"action": "identify", "model": "ZY-4182", "revision": "C"}
HAND = [
    ("I transcribed ZY-4182. It plugs into an RJ45 socket.", ETHERNET),
    ("Scanned zy4182. The tag says revision C.", WIFI),
    ("The smudged text looks like ZY 4183. Can you identify it?", CLARIFY),
    ("Could be ZY-4182 or ZY-4183. It bears seal number 91.", CLARIFY),
    ("The label might read ZY-4182. The unit connects via 802.3.", ETHERNET),
    ("Scanner returned ZY-4813. Which model is listed?", CLARIFY),
]


def main():
    counts = Counter()
    for text, expected in HAND:
        case = {"intake": RULES, "catalog": ROWS, "request": text}
        observed = [fn(case) for fn in (baseline, candidate)]
        print(text, observed, "gold", expected)
    by_slice = {}
    for seed in range(1200):
        result = trial(seed)
        assert set(result) == {"case", "gold", "baseline", "candidate", "slice"}
        family = result["slice"]
        summary = by_slice.setdefault(family, Counter())
        for key in ("baseline", "candidate"):
            matches = result[key] == result["gold"]
            summary[key] += matches
            counts[key] += matches
            counts[key + "_wrong_id"] += not matches and result[key]["action"] == "identify"
        counts["gold_clarify"] += result["gold"]["action"] == "clarify"
    print(counts)
    print(by_slice)


if __name__ == "__main__":
    main()
