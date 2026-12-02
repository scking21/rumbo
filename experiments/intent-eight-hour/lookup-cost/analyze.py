"""Summarize paired lookup timings with records as the bootstrap unit."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
from math import floor
from pathlib import Path
import random
from statistics import median


ARMS = ("base", "candidate")
METRICS = ("wall_ns", "cpu_ns")
BOOTSTRAPS = 10_000
SEED = 8620261202


def quantile(values, probability):
    if not values:
        return None
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    index = floor(position)
    if index == len(ordered) - 1:
        return ordered[-1]
    return ordered[index] + (position - index) * (ordered[index + 1] - ordered[index])


@lru_cache(maxsize=8)
def bootstrap_draws(size):
    rng = random.Random(SEED)
    indices = range(size)
    return [rng.choices(indices, k=size) for _ in range(BOOTSTRAPS)]


def interval(by_group):
    """Resample record summaries with replacement, preserving within-record dependence."""
    values = [value for _, value in sorted(by_group.items()) if value is not None]
    result = {
        "groups_defined": len(values),
        "groups_undefined": len(by_group) - len(values),
        "median": median(values) if values else None,
        "ci95": None,
    }
    if len(values) >= 2:
        samples = [median(values[i] for i in draw) for draw in bootstrap_draws(len(values))]
        result["ci95"] = [quantile(samples, 0.025), quantile(samples, 0.975)]
    return result


def means(pair, metric):
    return tuple(pair[arm][metric] / pair["iterations"] for arm in ARMS)


def pct(base, candidate):
    return 100 * (candidate / base - 1) if base else None


def cases_from(rows, calculate):
    per_case = defaultdict(list)
    for row in rows:
        per_case[row["group"], row["case"]].append(calculate(row))
    return {key: defined_median(values) for key, values in per_case.items()}


def defined_median(values):
    available = [v for v in values if v is not None]
    return median(available) if available else None


def groups_from(by_case):
    grouped = defaultdict(list)
    for (group, _), value in by_case.items():
        grouped[group].append(value)
    return {group: defined_median(values) for group, values in grouped.items()}


def delta(pair, metric):
    base, candidate = means(pair, metric)
    return candidate - base


def counts(rows):
    return {
        "paired_batches": len(rows),
        "invocations_per_arm": sum(r["iterations"] for r in rows),
        "groups": len({r["group"] for r in rows}),
        "cases": len({(r["group"], r["case"]) for r in rows}),
        "first_arm_counts": dict(Counter(r["first"] for r in rows)),
    }


def metric_summary(rows, metric):
    arm_times = {arm: [] for arm in ARMS}
    for pair in rows:
        for arm, value in zip(ARMS, means(pair, metric)):
            arm_times[arm].append(value)
    by_arm = {
        arm: groups_from(cases_from(rows, lambda r: r[arm][metric] / r["iterations"]))
        for arm in ARMS
    }
    group_ratios = {g: pct(value, by_arm["candidate"][g]) for g, value in by_arm["base"].items()}
    paired_deltas = groups_from(cases_from(rows, lambda r: delta(r, metric)))
    paired_ratios = groups_from(cases_from(rows, lambda r: pct(*means(r, metric))))
    by_order = {}
    for first in ARMS:
        subset = [r for r in rows if r["first"] == first]
        group_deltas = groups_from(cases_from(subset, lambda r: delta(r, metric)))
        by_order[first] = {**counts(subset), "median_paired_delta_ns": defined_median(group_deltas.values())}
    return {
        "arm_batch_mean_quantiles_ns": {
            arm: {"p50": quantile(values, 0.5), "p95": quantile(values, 0.95)}
            for arm, values in arm_times.items()
        },
        "paired_delta_ns": interval(paired_deltas),
        "paired_relative_percent": interval(paired_ratios),
        "relative_percent_from_group_arm_medians": interval(group_ratios),
        "by_first_arm": by_order,
    }


def interaction(quoted, pointer):
    result = {}
    for metric in METRICS:
        a = cases_from(quoted, lambda r: delta(r, metric))
        b = cases_from(pointer, lambda r: delta(r, metric))
        matched = a.keys() & b.keys()
        result.update(matched_cases=len(matched), quoted_only_cases=len(a) - len(matched),
                      pointer_only_cases=len(b) - len(matched))
        result[metric] = interval(groups_from({key: a[key] - b[key] for key in matched}))
    return result


def cost(rows):
    return {
        **counts(rows),
        "arms": {
            arm: {metric: sum(r[arm][metric] for r in rows) for metric in METRICS}
            for arm in ARMS
        },
    }


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    seen = set()
    rows = []
    with opener(path, "rt", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            r = json.loads(line)
            key = tuple(r[k] for k in ("phase", "condition", "group", "case", "repeat"))
            if key in seen:
                raise ValueError(f"Duplicate paired observation at line {line_no}: {key}")
            seen.add(key)
            if r["first"] not in ARMS or not isinstance(r["iterations"], int) or r["iterations"] < 1:
                raise ValueError(f"Invalid order or iteration count at line {line_no}")
            if any(not isinstance(r[arm][metric], int) or r[arm][metric] < 0
                   for arm in ARMS for metric in METRICS):
                raise ValueError(f"Expected nonnegative integer timer values at line {line_no}")
            rows.append(r)
    if not rows:
        raise ValueError("No paired measurements")
    return rows


def analyze(rows):
    phases = defaultdict(list)
    for row in rows:
        phases[row["phase"]].append(row)
    conditions = {}
    interactions = {}
    for phase, phase_rows in sorted(phases.items()):
        subsets = defaultdict(list)
        for row in phase_rows:
            subsets[row["condition"]].append(row)
        conditions[phase] = {
            condition: {**counts(subset), **{metric: metric_summary(subset, metric) for metric in METRICS}}
            for condition, subset in sorted(subsets.items())
        }
        if "quoted" in subsets and "pointer" in subsets:
            interactions[phase] = interaction(subsets["quoted"], subsets["pointer"])
    return {
        "method": {
            "bootstrap_draws": BOOTSTRAPS, "bootstrap_seed": SEED,
            "group": "Record for lookup phases and independently scheduled acquisition block for initialization.",
            "paired_delta": "Candidate minus base per-invocation batch means, median across replicates per question, questions per record, then records.",
            "paired_relative_percent": "Same aggregation applied to 100 * (candidate / base - 1) for each pair.",
            "relative_percent_from_group_arm_medians": "Aggregate each arm over replicates then questions, take the relative change per record, then the median across records.",
            "interval": "2.5th and 97.5th percentiles of bootstrapped medians resampling records with replacement. An interval is undefined with fewer than two records.",
            "tails": "Descriptive p50 and p95 across the observed per-arm batch means. Warm batch tails summarize batch means.",
            "interaction": "Within each question subtract pointer paired overhead from quoted paired overhead. Take the median across questions within each record and bootstrap the record-level medians. The primary interaction is warm_renderer.",
            "cost": "Measured durations summed across actual paired arm batches; excludes harness setup, checks and intervals between batches.",
        },
        "conditions": conditions,
        "quoted_minus_pointer_paired_delta_ns": interactions,
        "measured_cost_ns": {
            "by_phase": {phase: cost(phase_rows) for phase, phase_rows in sorted(phases.items())},
            "total": cost(rows),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurements", type=Path, help="Paired JSON Lines measurements, optionally gzipped")
    args = parser.parse_args()
    print(json.dumps(analyze(load(args.measurements)), indent=2, sort_keys=True, allow_nan=False))
