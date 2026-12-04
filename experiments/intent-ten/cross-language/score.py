"""Score the committed per-ID outcomes offline. Run with Python 3.9+."""

from collections import Counter
import csv
from pathlib import Path
import random

LABELS = (
    "alarm_query", "alarm_remove", "alarm_set",
    "calendar_query", "calendar_remove", "calendar_set",
    "lists_createoradd", "lists_query", "lists_remove",
)
ARMS = ("english", "direct", "aligned", "scrambled", "spanish")
HERE = Path(__file__).resolve().parent


def grouped(rows):
    return [[r for r in rows if r["gold"] == label] for label in LABELS]


def correct(rows, arm):
    return sum(r[arm] == r["gold"] for r in rows)


def paired_interval(rows):
    groups = [[int(r["aligned"] == r["gold"]) - int(r["direct"] == r["gold"])
               for r in group] for group in grouped(rows)]
    rng = random.Random(41027)
    results = []
    for _ in range(2000):
        diffs = [sum(rng.choices(g, k=len(g))) / len(g) for g in groups]
        results.append(sum(diffs) / len(diffs))
    results.sort()
    return results[49], results[1949]


def report(rows, title):
    print(f"\n{title} ({len(rows)} IDs)\n")
    groups = grouped(rows)
    print("arm            correct   answered    macro recall")
    for arm in ARMS:
        answered = sum(r[arm] != "?" for r in rows)
        macro = sum(correct(g, arm) / len(g) for g in groups) / len(groups)
        print(f"{arm:<13}  {correct(rows, arm):>4}       {answered:>4}        {macro:.2%}")
    lo, hi = paired_interval(rows)
    gain = sum((correct(g, "aligned") - correct(g, "direct")) / len(g) for g in groups) / len(groups)
    print(f"Aligned minus direct: {gain*100:+.2f} points, paired stratified 95% bootstrap "
          f"interval {lo*100:+.2f} to {hi*100:+.2f} points")


def main():
    with (HERE / "predictions.tsv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    if len({r["id"] for r in rows}) != len(rows) or {r["gold"] for r in rows} != set(LABELS):
        raise ValueError("Duplicate IDs or invalid class coverage")
    for r in rows:
        if r["seen_surface"] not in ("0", "1") or any(r[a] not in (*LABELS, "?") for a in ARMS):
            raise ValueError("Invalid outcome")
    report(rows, "Official test")
    report([r for r in rows if r["seen_surface"] == "0"], "After exact-surface exclusion")
    print("\nIntent / denominator / number correct")
    print("gold               total   " + "  ".join(f"{a:>9}" for a in ARMS))
    for label, group in zip(LABELS, grouped(rows)):
        print(f"{label:<17}  {len(group):>4}   " + "  ".join(f"{correct(group, a):>9}" for a in ARMS))
    transitions = Counter((r["direct"] == r["gold"], r["aligned"] == r["gold"]) for r in rows)
    print(f"\nDirect wrong, aligned right: {transitions[False, True]}. "
          f"Direct right, aligned wrong: {transitions[True, False]}.")
    errors = Counter((r["gold"], r["aligned"]) for r in rows if r["gold"] != r["aligned"])
    print("Most frequent aligned errors:", errors.most_common(5))
    print("Retrospective check by nearest translation pair")
    for name, group in (
        ("Same intent", [r for r in rows if r["nearest_pair_gold"] == r["gold"]]),
        ("Different selected intent", [r for r in rows if r["nearest_pair_gold"] in LABELS
                                       and r["nearest_pair_gold"] != r["gold"]]),
        ("Outside the selected intents", [r for r in rows if r["nearest_pair_gold"] not in LABELS]),
    ):
        print(f"{name}: {correct(group, 'aligned')}/{len(group)} aligned correct")


if __name__ == "__main__":
    main()
