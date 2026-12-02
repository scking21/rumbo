"""Hand-specified controls and expected actions; run with python -B handcheck.py."""
from experiment import GUIDE, baseline, candidate, gold


def check():
    proposals = [
        {"id": "A", "track": "health", "impact": 94, "submission": 4},
        {"id": "B", "track": "climate", "impact": 99, "submission": 2},
        {"id": "C", "track": "health", "impact": 88, "submission": 5},
        {"id": "D", "track": "health", "impact": 88, "submission": 1},
        {"id": "E", "track": "health", "impact": 71, "submission": 3},
    ]
    prefix = "From the health track, choose "
    suffix = " proposals by highest impact."
    early = " Earlier submissions win ties."
    group = " Include everyone tied at the cutoff."
    first = "Choose up to 2 proposals across all tracks by highest impact. Then keep only the health track."
    shift = ("Choose up to 2 proposals by highest impact. Every track competes for the initial cut. "
             "Cross off proposals outside the health track once that cut is final. No backfill.")

    # Each answer was derived from the five displayed proposals by hand.
    examples = [
        (prefix + "up to 2" + suffix + early, 3, 2, False, False, "early", {"action": "select", "ids": ["A", "D"]}),
        (prefix + "up to 2" + suffix + " For tied scores, prefer the latest submission.", 3, 2, False, False, "late", {"action": "select", "ids": ["A", "C"]}),
        (prefix + "the first 2" + suffix + group, 3, 2, False, False, "all", {"action": "select", "ids": ["A", "C", "D"]}),
        (prefix + "the first 2" + suffix + group, 2, 2, False, False, "all", {"action": "ask_tie", "ids": ["C", "D"]}),
        (prefix + "up to 2" + suffix, 3, 2, False, False, "ask", {"action": "ask_tie", "ids": ["C", "D"]}),
        (prefix + "up to 3" + suffix, 3, 3, False, False, "ask", {"action": "select", "ids": ["A", "C", "D"]}),
        (prefix + "at least 5" + suffix + early, 6, 5, True, False, "early", {"action": "report_shortfall", "required": 5, "available": 4}),
        (prefix + "as many as 5" + suffix + early, 6, 5, False, False, "early", {"action": "select", "ids": ["A", "C", "D", "E"]}),
        (prefix + "at least 4" + suffix + early, 3, 4, True, False, "early", {"action": "report_shortfall", "required": 4, "available": 3}),
        (first + early, 3, 2, False, True, "early", {"action": "select", "ids": ["A"]}),
        (shift + early, 3, 2, False, True, "early", {"action": "select", "ids": ["A"]}),
    ]
    counts = [0, 0, 0]
    for request, slots, k, minimum, post, tie, expected in examples:
        case = {"request": request, "slots": slots, "desk_rules": GUIDE, "proposals": proposals}
        intent = (k, minimum, post, tie, "health", "impact", True)
        predictions = (gold(case, intent), baseline(case), candidate(case))
        for i, prediction in enumerate(predictions):
            counts[i] += prediction == expected
        assert predictions[0] == expected, (request, expected, predictions[0])
    print("hand controls", len(examples), "oracle/baseline/candidate exact", counts)


if __name__ == "__main__":
    check()
