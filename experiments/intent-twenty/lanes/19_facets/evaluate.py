"""Run handwritten checks, paired generated trials and a matched lookup benchmark."""
from collections import Counter
from statistics import median
from time import perf_counter

from experiment import baseline, candidate, trial


def hand_checks():
    options = [
        {"id": "through", "legs": [{"features": ["bike space", "step-free access"]}]},
        {"id": "change", "legs": [{"features": ["bike space"]}, {"features": ["step-free access"]}]},
        {"id": "empty", "legs": []},
        {"id": "walk", "legs": [{"features": ["step-free access"]}]},
    ]
    local = {"action": "return", "ids": ["through"]}
    spread = {"action": "return", "ids": ["change", "through"]}
    probes = [
        ("I need cycle spaces and level boarding on the same leg.", local),
        ("Find bike space and step-free access. Different legs are fine.", spread),
        ("Cycle spaces and step-free boarding. These need not be on the same leg.", spread),
        ("Bike storage and level boarding can be split. Wait, different legs won't work.", local),
        ("Bike space and step-free access must coincide. Actually, different legs will work.", spread),
        ("Bike space and level boarding. Ask me which scope I prefer.", {"action": "clarify", "field": "facet_scope"}),
        ("Level boarding please.", {"action": "return", "ids": ["change", "through", "walk"]}),
        ("A single leg with bike storage and a quiet zone.", {"action": "return", "ids": []}),
        ("Bike space and step-free access, please. Changing legs to tick everything off suits me.", spread),
    ]
    counts = [0, 0]
    for request, target in probes:
        case = {"domain": "rail", "request": request, "records": options}
        for index, predict in enumerate((baseline, candidate)):
            counts[index] += predict(case) == target
    print("Hand checks (baseline, candidate, total):", *counts, len(probes))


def main():
    hand_checks()
    pairs = Counter()
    families = Counter()
    cases = []
    for seed in range(1800):
        result = trial(seed)
        family = result["slice"]
        for name in ("baseline", "candidate"):
            families[(family, name)] += result[name] == result["gold"]
        pairs[(result["baseline"] == result["gold"], result["candidate"] == result["gold"])] += 1
        cases.append(result["case"])
    print("Paired results:", sorted(pairs.items()))
    for family in sorted({key[0] for key in families}):
        print(family, families[(family, "baseline")], families[(family, "candidate")], "/ 200")

    # Alternate order, reuse identical materialized cases, time only the public entry points.
    samples = {baseline: [], candidate: []}
    for turn in range(8):
        predictors = (baseline, candidate) if turn % 2 == 0 else (candidate, baseline)
        for predict in predictors:
            start = perf_counter()
            for case in cases:
                predict(case)
            samples[predict].append(perf_counter() - start)
    for predict, timings in samples.items():
        print(predict.__name__, round(len(cases) / median(timings)), "queries/s")


if __name__ == "__main__":
    main()
