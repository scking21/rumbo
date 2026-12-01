"""Reproduce development, fresh-seed, and independently written hand counts."""
import collections
import json
from pathlib import Path

import experiment


def summarize(records):
    slices = collections.defaultdict(lambda: [0, 0, 0])
    paired = collections.Counter()
    errors = collections.Counter()
    distinct_evidence = set()
    max_bytes = 0
    for record in records:
        case = record["case"]
        evidence = (case["query"], case["cwd"], tuple(sorted(
            (row["name"], row["folder"], row["modified"]) for row in case["artifacts"])))
        distinct_evidence.add(evidence)
        max_bytes = max(max_bytes, len(json.dumps(case).encode()))
        gold, baseline, candidate = (record[key] for key in ("gold", "baseline", "candidate"))
        counts = slices[record["slice"]]
        counts[0] += 1
        counts[1] += baseline == gold
        counts[2] += candidate == gold
        paired[(baseline == gold, candidate == gold)] += 1
        if candidate != gold:
            errors[(candidate["action"], gold["action"])] += 1
    for name, counts in sorted(slices.items()):
        print(name, *counts)
    print("totals", *map(sum, zip(*slices.values())))
    print("paired correctness", sorted(paired.items()))
    print("candidate disagreements (prediction, gold)", sorted(errors.items()))
    print("distinct evidence omitting IDs and order", len(distinct_evidence), "max case bytes", max_bytes)


def hand_records():
    fixtures = json.loads(Path(__file__).with_name("hand_cases.json").read_text())
    for item in fixtures:
        case = item["case"]
        yield {"case": case, "gold": item["gold"], "baseline": experiment.baseline(case),
               "candidate": experiment.candidate(case), "slice": item["family"]}


if __name__ == "__main__":
    for name, records in (
        ("development", (experiment.trial(seed) for seed in range(2048))),
        ("fresh seeds", (experiment.trial(seed) for seed in range(90000, 92048))),
        ("independent hand cases", hand_records()),
    ):
        print(name)
        summarize(records)
