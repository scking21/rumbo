"""Local checks and matched policy timing. Run with python -B evaluate.py."""
from collections import Counter, defaultdict
from itertools import combinations
import json
from statistics import median
from time import process_time_ns

from experiment import (baseline, baseline_pack, candidate, candidate_pack, consume,
                        make_case, parse, trial)


def chars(lines):
    return sum(len(x) + 1 for x in lines)


def handchecks():
    good = {"action": "send", "recipient": "studio", "encoding": "PDF",
            "handling": "sealed", "supported": True}
    near = "DISPATCH M2 | studio / PDF / sealed | Shipping."
    root = "ORDER T-4 | A or B | Atlas."
    direct = "DISPATCH B | studio / PDF / sealed | Confirmed by the print coordinator."
    trap = "ROUTE A | C | Go."
    loop = "ROUTE C | A | Roster."
    lone = "ORDER T-4 | X | Atlas."
    hop = "ROUTE X | Y | Décembre."
    last = "DISPATCH Y | studio / PDF / sealed | Filed."
    neighboring = "ORDER T-4B | M2 | Atlas."
    forks = "ORDER T-4 | X or Q | Atlas."
    alternate = "ROUTE Q | Y | Details in print office ledger."
    fixtures = [
        ("exact", [root, trap, loop, direct, near, neighboring], [root, direct], 0),
        ("one short", [root, trap, loop, direct, near, neighboring], [root, direct], -1),
        ("unicode", [near, neighboring, last, hop, lone], [lone, hop, last], 0),
        ("shared suffix", [last, alternate, neighboring, near, forks, hop], [forks, hop, last], 0),
        ("root will not fit", [root, direct, near], [root, direct], -chars([direct]) - 1),
    ]
    for name, sources, known_proof, delta in fixtures:
        minimum = chars(known_proof)
        budget = minimum + delta
        case = {"request": "Send the atlas for T-4.", "order": "T-4",
                "sources": sources, "budget": budget}
        # Exhaust all source subsets for the five small hand-written fixtures.
        feasible = []
        for n in range(1, len(sources) + 1):
            feasible.extend(chars(ss) for ss in combinations(sources, n)
                            if consume("T-4", ss) == good)
        assert min(feasible) == minimum, name
        expect = good if budget >= minimum else {"action": "request_more_space"}
        assert candidate(case) == expect, name
        assert chars(candidate_pack(case)) == (minimum if budget >= minimum else 0), name
        print("hand", name, "budget", budget, "minimum", minimum,
              "baseline", baseline(case)["action"], "candidate", candidate(case)["action"])
    assert consume("T-4", [near, neighboring]) == {"action": "request_more_space"}


def main():
    handchecks()
    cases = []
    distinct = set()
    families = defaultdict(Counter)
    lucky = 0
    packed_chars = Counter()
    for seed in range(2048):
        case, gold, family = make_case(seed)
        cases.append(case)
        distinct.add(json.dumps(case, sort_keys=True))
        reports = {}
        for name, pack in (("baseline", baseline_pack), ("candidate", candidate_pack)):
            handoff = pack(case)
            size = chars(handoff)
            assert size <= case["budget"] and set(handoff) <= set(case["sources"])
            assert len(set(handoff)) == len(handoff)
            packed_chars[name] += size
            result = consume(case["order"], handoff)
            families[family][name] += result == gold
            reports[name] = result
            if name == "baseline" and gold["action"] == "send" and result != gold:
                # Optimistic coincidence bound, not an alternative receiver score.
                lucky += any(r.action == gold for r in parse(handoff).values())
        families[family]["total"] += 1
        assert reports["candidate"] == gold, seed
        if seed < 16:
            assert trial(seed) == {"case": case, "slice": family, "gold": gold, **reports}
    print("distinct public inputs", len(distinct), "of", len(cases))
    print("size in chars, mean", {k: round(v / len(cases), 1) for k, v in packed_chars.items()})
    for family, count in sorted(families.items()):
        print(family, count["baseline"], count["candidate"], "of", count["total"])
    print("failed feasible baseline handoffs with matching unproven dispatch", lucky)
    # Use identical pre-generated cases. Rotate order to reduce order effects.
    timings = defaultdict(list)
    methods = [(baseline, "baseline"), (candidate, "candidate")]
    for repeat in range(4):
        for method, name in (methods if repeat % 2 == 0 else methods[::-1]):
            start = process_time_ns()
            for case in cases:
                method(case)
            timings[name].append((process_time_ns() - start) / len(cases) / 1000)
    print("median CPU microseconds per case", {k: round(median(v), 1) for k, v in timings.items()})


if __name__ == "__main__":
    main()
