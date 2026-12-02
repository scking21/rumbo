"""Hand checks, cross-implementation small-board checks and a disjoint smoke sample."""
from collections import Counter
import itertools
import json
import random

from experiment import BASES, ORDERS, candidate, conventional, shipment, specification, trial


def board(stock, rows, request, standing=None):
    return {"on_hand": stock + 4, "protected": 4, "due_next_week": 11,
            "standing_basis": standing, "standing_tiebreak": None, "instruction": request,
            "groups": [{"site": chr(65 + i), "participants": p, "requested": d, "receiving_limit": c,
                        "waiting_days": 8 - i, "rotation_rank": i + 1}
                       for i, (p, d, c) in enumerate(rows)]}


def expected(counts=None, unused=0):
    if counts is None:
        return {"action": "clarify"}
    return {"action": "release", "shipment": dict(zip("ABC", counts)), "left_available": unused}


def hand_checks():
    rows = [(2, 6, 10), (4, 3, 10), (6, 9, 10)]
    checks = [
        (board(9, rows, "Give each group equal weight."), expected((3, 3, 3))),
        (board(9, rows, "Allocate per participant. Use waiting time."), expected((2, 3, 4))),
        (board(9, rows, "Use request totals. Use the rotation."), expected((3, 2, 4))),
        (board(9, rows, "Use request totals."), expected()),
        (board(9, rows, "Distribute fairly."), expected()),
        (board(0, rows, "Distribute fairly."), expected((0, 0, 0))),
        (board(8, [(20, 8, 1), (1, 3, 9), (1, 9, 9)], "Allocate per participant."), expected((1, 3, 4))),
        (board(24, rows, "Distribute fairly."), expected((6, 3, 9), 6)),
        (board(4, [(3, 5, 8), (4, 5, 8)], "Find a fair split."), expected((2, 2))),
        (board(9, rows, "Use either headcount or request totals.", "groups"), expected()),
        (board(9, rows, "Give each site the same initial quota."), expected((3, 3, 3))),
        (board(9, rows, "Give tied extras in rotation order. Scale the shares by headcount."),
         expected((2, 3, 4))),
    ]
    for policy in (conventional, candidate):
        misses = [i + 1 for i, (case, result) in enumerate(checks) if policy(case) != result]
        print("hand", policy.__name__, "total", len(checks), "missed", misses)


def crosscheck():
    # Exercise all possible strict priorities on the same board. The independent
    # gold solver enumerates the tied subsets directly when priority is omitted.
    designs = 0
    for seed in range(128):
        rng = random.Random(seed)
        n = rng.randrange(2, 5)
        rows = [(rng.randint(1, 8), rng.randint(0, 11), rng.randint(0, 9)) for _ in range(n)]
        case = board(rng.randint(0, 24), rows, "")
        for basis in BASES:
            for order in ORDERS:
                assert specification(case, (basis,), order) == shipment(case, basis, order)
            outputs = set()
            for permutation in itertools.permutations(range(n)):
                for i, position in enumerate(permutation):
                    case["groups"][i]["rotation_rank"] = position + 1
                result = shipment(case, basis, "rotation")
                counts = tuple(result["shipment"].values())
                assert all(0 <= v <= min(d, c) for v, (_, d, c) in zip(counts, rows))
                assert sum(counts) == min(case["on_hand"] - case["protected"], sum(min(d, c) for _, d, c in rows))
                outputs.add(counts)
            reference = specification(case, (basis,), None)
            assert (reference == {"action": "clarify"}) == (len(outputs) > 1)
            if len(outputs) == 1:
                assert tuple(reference["shipment"].values()) in outputs
            designs += 1
    print("crosschecked board/basis pairs", designs)


def smoke():
    enc = lambda x: json.dumps(x, sort_keys=True, separators=(",", ":"))
    distinct = set()
    slices = {}
    correct = Counter()
    for seed in range(4096, 6144):
        row = trial(seed)
        assert set(row) == {"case", "baseline", "candidate", "gold", "slice"}
        distinct.add(enc(row["case"]))
        counts = slices.setdefault(row["slice"], Counter())
        counts["total"] += 1
        for name in ("baseline", "candidate"):
            ok = row[name] == row["gold"]
            counts[name] += ok
            correct[name] += ok
    print("smoke seeds 4096..6143", "distinct", len(distinct), dict(correct))
    for name, counts in sorted(slices.items()):
        print(name, counts["total"], counts["baseline"], counts["candidate"])


if __name__ == "__main__":
    hand_checks()
    crosscheck()
    smoke()
