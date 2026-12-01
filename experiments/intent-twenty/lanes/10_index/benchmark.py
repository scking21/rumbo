"""Time matched build, append and repeated-query batches with stdlib clocks."""

import argparse
import gc
import json
import math
import platform
import random
import statistics
import time

from experiment import Index, OWNERS, Scan, revision


def workload(seed, size, nqueries):
    rng = random.Random(seed + size)
    tasks = ["T%05d" % n for n in range(max(8, size // 5))]
    history = []
    live_revisions = []
    for pos in range(size + size // 4):
        if live_revisions and rng.random() < 0.12:
            i = rng.randrange(len(live_revisions))
            target = live_revisions[i]
            live_revisions[i] = live_revisions[-1]
            live_revisions.pop()
            history.append(["retract", target])
        else:
            owner = rng.choice(OWNERS)
            status = rng.choice(("ready", "ready", "conflict", "done", "invalid", "waiting"))
            history.append(revision(rng, rng.choice(tasks), owner, status, rng.randrange(12)))
            live_revisions.append(pos)
    owners = OWNERS + ("unassigned",)
    return history[:size], history[size:], [rng.choice(owners) for _ in range(nqueries)]


def reference(log, owner):
    # Global compaction oracle, independent of both query implementations.
    excluded = {event[1] for event in log if event[0] == "retract"}
    rows = {event[1]: event for i, event in enumerate(log)
            if event[0] == "set" and i not in excluded}
    options = [r for r in rows.values() if r[2] == owner and r[3] in ("conflict", "ready")]
    if not options:
        return {"action": "idle"}
    row = sorted(options, key=lambda r: (-r[4], r[1]))[0]
    if row[3] == "conflict":
        return {"action": "clarify", "task": row[1], "options": row[5]}
    return {"action": "work", "task": row[1], "step": row[5]}


def check(prefix, updates, queries):
    for cls in (Scan, Index):
        obj = cls(prefix.copy())
        for owner in sorted(set(queries)):
            assert obj.query(owner) == reference(prefix, owner)
        obj.update(updates)
        for owner in sorted(set(queries)):
            assert obj.query(owner) == reference(prefix + updates, owner)


def timed(cls, prefix, updates, queries):
    # The uncached scan can read the raw list directly. Each repetition owns its
    # input so mutating the scan's log cannot affect another method or round.
    raw = prefix.copy()
    start = time.perf_counter_ns()
    obj = cls(raw)
    built = time.perf_counter_ns()
    obj.update(updates)
    updated = time.perf_counter_ns()
    for owner in queries:
        obj.query(owner)
    queried = time.perf_counter_ns()
    return [(built - start) / 1000, (updated - built) / 1000,
            (queried - updated) / (1000 * len(queries))]


def measure(seed, size, rounds, queries):
    prefix, updates, owners = workload(seed, size, queries)
    check(prefix, updates, owners)
    # Warm both paths and alternate first position across measured paired rounds.
    classes = (Scan, Index)
    for cls in classes:
        timed(cls, prefix, updates, owners)
    samples = {cls.__name__: [] for cls in classes}
    gc.disable()
    try:
        for round_id in range(rounds):
            for cls in classes[::1 if round_id % 2 == 0 else -1]:
                samples[cls.__name__].append(timed(cls, prefix, updates, owners))
    finally:
        gc.enable()
    medians = {name: list(map(statistics.median, zip(*data))) for name, data in samples.items()}
    base, idx = medians["Scan"], medians["Index"]
    savings = base[2] - idx[2]
    overhead = idx[0] + idx[1] - base[0] - base[1]
    threshold = max(0, math.ceil(overhead / savings)) if savings > 0 else None
    return {"initial_events": size, "appended_events": len(updates),
            "metrics": ["build_us", "append_batch_us", "query_us"],
            "median": medians, "break_even_queries": threshold, "samples": samples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261201)
    parser.add_argument("--rounds", type=int, default=16)
    parser.add_argument("--queries", type=int, default=192)
    opts = parser.parse_args()
    if min(opts.rounds, opts.queries) < 1:
        parser.error("rounds and queries must be positive")
    out = {"seed": opts.seed, "rounds": opts.rounds, "queries_per_round": opts.queries,
           "python": platform.python_version(), "platform": platform.platform(),
           "clock": "perf_counter_ns",
           "workloads": [measure(opts.seed, n, opts.rounds, opts.queries) for n in (64, 512, 4096)]}
    print(json.dumps(out, indent=2))
