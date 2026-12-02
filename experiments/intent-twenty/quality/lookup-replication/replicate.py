"""Paired in-memory lookup measurements. Run with -B and PYTHONHASHSEED=0."""
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import random
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SEEDS = (774301, 774317, 774331)
SIZES = (64, 512, 4096)
READS = (1, 4, 8, 16, 64)
PROFILES = ("team", "dispatch")
GROUPS = 8
WARM_READS = 128
SOURCE_SHA = "d779ff3db3869f5d1fba04cda0856851fc74b05d0f7999b555c5b6b7f19a424b"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def data(seed, n, profile):
    # One random trace per profile, size and seed. Common prefixes of the
    # request stream permit comparing read counts on the same measured history.
    rng = random.Random(f"lookup-replica-1/{seed}/{n}/{profile}")
    owners = [f"owner-{i:02}" for i in range(16)]
    # Team queues have more follow-up revisions. Dispatch has more distinct
    # tickets assigned to one owner, stressing the sorted owner buckets.
    task_count = n // (4 if profile == "team" else 2)
    tasks = [f"case-{i:05}" for i in range(task_count)]
    assigned = {}
    removable = []
    log = []
    nwrite = n // 4 if profile == "team" else n
    for pos in range(n + nwrite):
        if removable and rng.random() < .09:
            i = rng.randrange(len(removable))
            target = removable[i]
            removable[i] = removable[-1]
            removable.pop()
            log.append(["retract", target])
            continue
        task = rng.choice(tasks)
        if task not in assigned or rng.random() < .17:
            hot = profile == "dispatch" and rng.random() < .80
            assigned[task] = owners[0] if hot else rng.choice(owners)
        status = rng.choices(["ready", "conflict", "done", "waiting", "invalid"], [47, 8, 20, 22, 3])[0]
        payload = None
        if status == "ready":
            payload = f"work-{pos}"
        if status == "conflict":
            payload = [f"defer-{pos}", f"review-{pos}"]
        log.append(["set", task, assigned[task], status, rng.randrange(8), payload])
        removable.append(pos)
    unused_probability = .25 if profile == "team" else .75
    queries = []
    for _ in range(WARM_READS):
        if rng.random() < unused_probability:
            queries.append(f"absent-{rng.randrange(4)}")
        elif profile == "dispatch" and rng.random() < .80:
            queries.append(owners[0])
        else:
            queries.append(rng.choice(owners))
    chunks = [log[n + i * nwrite // GROUPS:n + (i + 1) * nwrite // GROUPS] for i in range(GROUPS)]
    return log[:n], chunks, queries


def actions(log):
    # Offline compaction: collect withdrawn positions, compact surviving full
    # decisions in chronological order, then sort the live rows by task rank.
    withdrawn = {row[1] for row in log if row[0] == "retract"}
    latest = {}
    for pos, row in enumerate(log):
        if row[0] == "set" and pos not in withdrawn:
            latest[row[1]] = row
    chosen = {}
    for _, task, owner, status, _, payload in sorted(latest.values(), key=lambda row: (-row[4], row[1])):
        if owner in chosen:
            continue
        if status == "conflict":
            chosen[owner] = {"action": "clarify", "task": task, "options": payload}
        elif status == "ready":
            chosen[owner] = {"action": "work", "task": task, "step": payload}
    return chosen


def batches(chunks, queries, nread):
    return [(chunk, queries[i*nread//GROUPS:(i+1)*nread//GROUPS]) for i, chunk in enumerate(chunks)]


def validate(classes, initial, chunks, queries):
    owners = sorted(set(queries) | {f"owner-{i:02}" for i in range(16)})
    log = initial.copy()
    results = {}
    checks = Counter()
    expected_at_prefix = []
    for chunk in [[], *chunks]:
        log.extend(chunk)
        expected_at_prefix.append(actions(log))
    for cls in classes:
        instance = cls(initial.copy())
        for i, expected in enumerate(expected_at_prefix):
            if i:
                instance.update(chunks[i-1])
            for owner in owners:
                gold = expected.get(owner, {"action": "idle"})
                actual = instance.query(owner)
                if actual != gold:
                    raise ValueError((cls.__name__, i, owner, gold, actual))
                checks[cls.__name__] += 1
    for q in READS:
        counts = Counter()
        for i, (_, requests) in enumerate(batches(chunks, queries, q), 1):
            counts.update(expected_at_prefix[i].get(o, {"action": "idle"})["action"] for o in requests)
        results[str(q)] = counts
    warm = Counter(expected_at_prefix[-1].get(o, {"action": "idle"})["action"] for o in queries)
    return {"comparisons": checks, "answers_by_read_count": results, "warm_answers": warm}


def measure(cls, initial, chunks, queries, nread):
    # Scan borrows the supplied list. Give each method its own shallow copy
    # outside the clocks. Separate processes are intentionally unnecessary.
    raw = initial.copy()
    schedule = batches(chunks, queries, nread) if nread else []
    if not nread:
        reader = cls(raw)
        for chunk in chunks:
            reader.update(chunk)
    cpu0 = time.process_time_ns()
    wall0 = time.perf_counter_ns()
    if nread:
        reader = cls(raw)
        for chunk, requests in schedule:
            reader.update(chunk)
            for owner in requests:
                reader.query(owner)
    else:
        for owner in queries:
            reader.query(owner)
    wall = time.perf_counter_ns() - wall0
    cpu = time.process_time_ns() - cpu0
    return {"wall_ns": wall, "process_ns": cpu}


def utc():
    return datetime.now(timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", type=Path, required=True, help="Directory containing original experiment.py")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--active-run", type=Path, help="Optional live campaign root. Stop on stale controller or workers.")
    args = parser.parse_args()
    source = args.lane / "experiment.py"
    source_digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_digest != SOURCE_SHA:
        raise SystemExit("Original source digest mismatch")
    spec = importlib.util.spec_from_file_location("retained_readers", source)
    lane = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lane)
    classes = (lane.Scan, lane.Index)
    started = time.monotonic()
    cpu_start = time.process_time()
    guard_records = []

    def budget():
        if time.process_time() - cpu_start > 18 or time.monotonic() - started > 450:
            raise RuntimeError("Bounded timing budget exhausted")
        if args.active_run:
            progress_file = args.active_run / "progress.json"
            state = json.loads(progress_file.read_text())
            attempt = args.active_run / f"attempt-{state['attempt']:03}"
            config = json.loads((attempt / "config.json").read_text())
            os.kill(config["supervisor_pid"], 0)
            checkpoint_age = time.time() - progress_file.stat().st_mtime
            worker_age = max(time.time() - (attempt / n / "heartbeat.json").stat().st_mtime for n in config["lanes"])
            if checkpoint_age > 15 or worker_age > config["batch_seconds"] + 17 or state["lanes"] != 20:
                raise RuntimeError(f"Campaign guard stopped measurement: {checkpoint_age=:.1f}, {worker_age=:.1f}")
            guard_records.append([round(checkpoint_age, 3), round(worker_age, 3), state["shared_seconds"]])

    meta = {"utc_start": utc(), "original_source_sha256": source_digest,
            "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "python": sys.version, "platform": platform.platform(), "hashseed": os.getenv("PYTHONHASHSEED"),
            "nice": os.getpriority(os.PRIO_PROCESS, 0), "gc": "default enabled",
            "perf_counter": str(time.get_clock_info("perf_counter")), "cpu_clock": str(time.get_clock_info("process_time")),
            "seeds": SEEDS, "sizes": SIZES, "mixed_reads": READS, "warm_reads": WARM_READS,
            "rounds_per_seed": 2, "campaign_guard": bool(args.active_run)}
    if meta["nice"] < 15 and args.active_run:
        raise SystemExit("Use nice -n 15 for measurements alongside the campaign")
    out = {"metadata": meta, "traces": [], "pairs": []}
    combinations = [(s, n, p) for s in SEEDS for n in SIZES for p in PROFILES]
    random.Random(87013).shuffle(combinations)
    for trace_id, (seed, n, profile) in enumerate(combinations):
        budget()
        initial, chunks, queries = data(seed, n, profile)
        key = {"profile": profile, "seed": seed, "initial_rows": n}
        out["traces"].append({**key, "update_rows": sum(map(len, chunks)), "trace_sha256": digest([initial, chunks, queries]),
                              "absent_owner_warm_requests": sum(owner.startswith("absent-") for owner in queries),
                              **validate(classes, initial, chunks, queries)})
        cases = [0, *READS]
        random.Random(f"paired-order/{seed}/{n}/{profile}").shuffle(cases)
        for j, q in enumerate(cases):
            for r in range(2):
                budget()
                order = classes if (trace_id + j + r) % 2 == 0 else classes[::-1]
                pair = {**key, "scenario": "mixed" if q else "warm", "requests": q or WARM_READS,
                        "round": r, "order": [c.__name__ for c in order]}
                for cls in order:
                    pair[cls.__name__] = measure(cls, initial, chunks, queries, q)
                out["pairs"].append(pair)
            time.sleep(.015)
    budget()
    meta.update(utc_end=utc(), elapsed_seconds=round(time.monotonic()-started, 6),
                process_seconds=round(time.process_time()-cpu_start, 6))
    if guard_records:
        meta["campaign_observations"] = {"samples": len(guard_records),
            "max_controller_progress_age_s": max(row[0] for row in guard_records),
            "max_worker_heartbeat_age_s": max(row[1] for row in guard_records),
            "shared_overlap_s_first_last": [guard_records[0][2], guard_records[-1][2]]}
    args.output.write_text(json.dumps(out, indent=2) + "\n")
    print(f"{len(out['traces'])} histories, {len(out['pairs'])} paired timings; {meta['process_seconds']:.2f} CPU seconds")


if __name__ == "__main__":
    main()
