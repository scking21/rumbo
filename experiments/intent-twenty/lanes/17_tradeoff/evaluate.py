"""Frozen hand decisions plus two reproducible seed blocks."""
import json
from collections import Counter
from experiment import baseline, candidate, trial

FAST = "Select the fastest passing replacement."
PRICE = "Minimize serving cost."
SECONDARY = "Minimize serving cost, then p95 latency."
BOTH = "Optimize speed and price. I have no priority between them."
NO_CAP = "Latency has no hard ceiling."
MS = "Allow a p95 increase of at most 5 ms over current."
PERCENT = "Allow a p95 increase of at most 5% over current."
POINTS = "Maximum accuracy loss versus current is 5 percentage points."
RELATIVE = "Maximum accuracy loss versus current is 5% relative."
OMITTED = "Maximum accuracy loss versus current is 5."
ASK_LIMIT = {"ask": "which_limit_may_change"}
ASK_RANK = {"ask": "prioritize_cost_or_latency"}
ASK_UNIT = {"ask": "accuracy_loss_unit"}
TIE = {"ask": "which_tied_config", "options": ["A", "B"]}


def hand():
    # Current measurements are 80.00% and 90 ms. The historical row deliberately differs.
    first = [("75.00%", 70, 6), ("76.00%", 93, 6)]
    cases = [
        (POINTS, NO_CAP, FAST, first, {"select": "A"}),
        (RELATIVE, NO_CAP, FAST, first, {"select": "B"}),
        (OMITTED, NO_CAP, FAST, first, ASK_UNIT),
        (OMITTED, MS, PRICE, [("75.80%", 70, 8), ("76.00%", 92, 7)], {"select": "B"}),
        (RELATIVE, MS, PRICE, [("80.00%", 95, 3), ("80.00%", 94, 7)], {"select": "A"}),
        (RELATIVE, PERCENT, PRICE, [("80.00%", 95, 3), ("80.00%", 94, 7)], {"select": "B"}),
        (POINTS, MS, PRICE, first, TIE),
        (POINTS, MS, SECONDARY, first, {"select": "A"}),
        (POINTS, MS, SECONDARY, [("77.00%", 94, 4), ("78.00%", 94, 4)], TIE),
        (RELATIVE, MS, BOTH, [("76.00%", 94, 4), ("77.00%", 90, 5)], ASK_RANK),
        (RELATIVE, MS, BOTH, [("76.00%", 94, 4), ("77.00%", 90, 4)], {"select": "B"}),
        (OMITTED, MS, PRICE, [("73.00%", 94, 4), ("74.00%", 90, 5)], ASK_LIMIT),
        ("Retain at least 95% of the current release's accuracy.",
         "Cap p95 at 105% of the current release's latency.", SECONDARY,
         [("75.99%", 80, 3), ("76.00%", 94, 4), ("76.01%", 95, 3)], {"select": "B"}),
        (OMITTED, MS, PRICE, [("75.50%", 70, 6), ("76.00%", 93, 6)], ASK_UNIT),
    ]
    counts = Counter()
    for a, t, goal, rows, expected in cases:
        public = {"current": {"accuracy": "80.00%", "p95_ms": 90},
                  "previous": {"accuracy": "90.15%", "p95_ms": 100},
                  "request": " ".join([goal, a, t]), "replacements": [
                      {"name": chr(65 + i), "accuracy": x, "p95_ms": y, "cents_per_batch": z}
                      for i, (x, y, z) in enumerate(rows)]}
        for label, reader in (("baseline", baseline), ("candidate", candidate)):
            result = reader(public)
            if label == "candidate":
                assert result == expected, (public, result, expected)
            counts[label] += result == expected
        reversed_table = {**public, "replacements": public["replacements"][::-1]}
        assert candidate(reversed_table) == expected
    return len(cases), counts


def run(start, n):
    seen = set()
    sizes = []
    families = {}
    wrong = Counter()
    for seed in range(start, start + n):
        result = trial(seed)
        assert result == trial(seed)
        assert set(result) == {"case", "gold", "baseline", "candidate", "slice"}
        public = json.dumps(result["case"], sort_keys=True, separators=(",", ":"))
        seen.add(public)
        sizes.append(len(public.encode()))
        entry = families.setdefault(result["slice"], Counter())
        entry["total"] += 1
        for policy in ("baseline", "candidate"):
            entry[policy] += result[policy] == result["gold"]
        assert result["candidate"] == result["gold"], (seed, result)
        if result["baseline"] != result["gold"]:
            wrong[result["gold"].get("ask", "select")] += 1
    print(start, n, len(seen), max(sizes), dict(wrong))
    for key, entry in sorted(families.items()):
        print(key, entry["total"], entry["baseline"], entry["candidate"])


if __name__ == "__main__":
    print("hand", hand())
    run(0, 2048)
    run(91000, 2048)
