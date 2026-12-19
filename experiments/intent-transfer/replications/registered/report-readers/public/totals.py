"""Show the raw per-person totals for a reader-chosen report population and period."""
import argparse
import csv
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_table(filename):
    with (HERE / filename).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def per_person(cohort, weeks):
    roster = [row for row in read_table("users.csv") if cohort == "both" or row["cohort"] == cohort]
    orders, fulfilled = Counter(), Counter()
    for event in read_table("events.csv"):
        if int(event["week"]) in weeks:
            key = (event["site"], event["user"])
            orders[key] += 1
            fulfilled[key] += int(event["fulfilled"])
    return [(r["site"], r["user"], r["cohort"], orders[r["site"], r["user"]],
             fulfilled[r["site"], r["user"]]) for r in roster]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", choices=("A", "B", "both"), required=True)
    parser.add_argument("--weeks", nargs="+", type=int, choices=(1, 2, 3), required=True)
    args = parser.parse_args()
    print("site,user,cohort,orders,fulfilled")
    for row in per_person(args.cohort, set(args.weeks)):
        print(",".join(map(str, row)))


if __name__ == "__main__":
    main()
