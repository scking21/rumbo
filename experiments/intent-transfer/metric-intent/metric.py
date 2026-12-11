"""Semantic metric plans and their shared exact rational evaluator."""
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
WEEKS = (1, 2, 3, 4)
TIERS = ("fast", "slow")


@dataclass(frozen=True)
class Plan:
    metric: str
    cohort: str = "all"
    week: str = "all"
    first: str = "A"


def read_table(name, delimiter=","):
    with (ROOT / name).open(newline="") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def load_data():
    users = defaultdict(dict)
    orders = defaultdict(list)
    for u in read_table("users.csv"):
        site = u["site"]
        assert u["user"] not in users[site] and u["tier"] in TIERS
        users[site][u["user"]] = (u["cohort"], u["tier"])
    ids = set()
    for e in read_table("events.csv"):
        site = e["site"]
        assert e["order_id"] not in ids and e["user"] in users[site]
        assert int(e["week"]) in WEEKS and e["fulfilled"] in ("0", "1")
        ids.add(e["order_id"])
        orders[site].append((e["user"], int(e["week"]), int(e["fulfilled"])))
    return {site: (roster, orders[site]) for site, roster in users.items()}


def average(values):
    return Fraction(sum(values), len(values)) if values else None


def rate(rows):
    return average([fulfilled for _, _, fulfilled in rows])


def cohort_rate(rows, roster, cohort, weighting):
    rows = [r for r in rows if roster[r[0]][0] == cohort]
    if weighting == "pooled":
        return rate(rows)
    rates = [rate([r for r in rows if roster[r[0]][1] == tier]) for tier in TIERS]
    return None if None in rates else average(rates)


def evaluate(plan, data):
    roster, orders = data
    weeks = WEEKS if plan.week == "all" else (int(plan.week),)
    roster = {u: cell for u, cell in roster.items()
              if plan.cohort == "all" or cell[0] == plan.cohort}
    rows = [r for r in orders if r[0] in roster and r[1] in weeks]
    counts = Counter(u for u, _, _ in rows)
    successes = Counter(u for u, _, fulfilled in rows if fulfilled)
    metric = plan.metric
    if metric.startswith("orders_"):
        n = len(roster) if metric == "orders_roster" else len(counts)
        return Fraction(len(rows), n) if n else None
    if metric == "share_orders":
        return Fraction(100 * sum(successes.values()), len(rows)) if rows else None
    if metric in ("share_roster", "share_active"):
        n = len(roster) if metric == "share_roster" else len(counts)
        return Fraction(100 * len(successes), n) if n else None
    if metric == "share_macro":
        return average([Fraction(100 * successes[u], n) for u, n in counts.items()])
    if metric.startswith("weeks_"):
        _, statistic, support = metric.split("_")
        by_week = Counter(w for _, w, _ in rows)
        values = [Fraction(by_week[w]) for w in weeks if support == "all" or by_week[w]]
        if statistic == "median":
            return median(values) if values else None
        return average(values)
    if metric.startswith("lift_"):
        _, weighting, scale = metric.split("_")
        reference = "B" if plan.first == "A" else "A"
        target = cohort_rate(rows, roster, plan.first, weighting)
        base = cohort_rate(rows, roster, reference, weighting)
        if target is None or base is None:
            return None
        if scale == "points":
            return 100 * (target - base)
        return 100 * (target - base) / base if base else None
    raise ValueError(f"Unknown metric {metric}")
