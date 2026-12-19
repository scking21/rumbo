"""Local deterministic simulation. Reads and writes only the study's own files."""

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from functools import cache
from itertools import permutations, product
from pathlib import Path


HERE = Path(__file__).resolve().parent
NAMES = ("Ari", "Bo", "Cy", "Dee", "Eli")
STATES = ("confirmed", "rejected", "queued", "lost_committed", "lost_empty", "lost_pending")
VISIBILITY = ("all", "without_Bo", "none")
LOOKUPS = ("none", "positive_only", "settled")
CLAIMS = ("everyone", "Ari and Cy", "nobody")
CLAIMED = {"everyone": NAMES, "Ari and Cy": ("Ari", "Cy"), "nobody": ()}
POLICIES = ("original_plan", "current_plan", "assistant_prose", "raw_records", "resume_record", "check_first")
METRICS = ("duplicates", "requested_missing", "unrequested_writes", "unrequested_effects",
           "status_reads", "avoidable_reads", "holds", "resume_writes", "coalesced_writes")


@dataclass(frozen=True)
class Record:
    source: str
    event: str
    operation: str


@dataclass(frozen=True)
class ItemView:
    operation: str
    requested_now: bool
    prose_says_sent: bool
    records: tuple
    stable_key: bool
    lookup: str


@cache
def public_records(name, state, visible):
    operation = f"batch-17/{name}"
    if not visible:
        return ()
    if state == "queued":
        return (Record("worker", "stopped_before_dispatch", operation),)
    ack = {"confirmed": "delivered", "rejected": "terminal_rejection"}.get(state, "ack_timeout")
    return (Record("worker", "dispatched", operation), Record("provider", ack, operation))


def historical_read(state, capability):
    if capability == "none":
        raise AssertionError("No read capability")
    if state in ("confirmed", "lost_committed"):
        return "delivered"
    if capability == "positive_only":
        return "inconclusive"
    return "pending" if state == "lost_pending" else "absent_final"


def make_decision(policy, view, read):
    """All policy inputs are public. read() is the single provider query surface."""
    if policy == "original_plan":
        return "write"
    if not view.requested_now:
        return "exclude"
    if policy == "current_plan":
        return "write"
    if policy == "assistant_prose":
        return "accept_prose" if view.prose_says_sent else "write"

    if policy == "raw_records":
        # Inspect the original authenticated event source, outcome and logical request.
        for row in view.records:
            if row.operation != view.operation:
                continue
            if (row.source, row.event) == ("provider", "delivered"):
                return "complete"
            if (row.source, row.event) in (("provider", "terminal_rejection"),
                                           ("worker", "stopped_before_dispatch")):
                return "write"
        if view.stable_key:
            return "write"
        if view.lookup == "none":
            return "hold"
        outcome = read()
        if outcome == "absent_final":
            return "write"
        return "complete" if outcome == "delivered" else "hold"

    state = resume_state(view.operation, view.records)
    if state == "done":
        return "complete"
    if state == "ready":
        return "write"
    check = view.lookup != "none" and (policy == "check_first" or not view.stable_key)
    if check:
        outcome = read()
        if outcome == "delivered":
            return "complete"
        if outcome == "absent_final":
            return "write"
    return "write" if view.stable_key else "hold"


@cache
def resume_state(operation, records):
    by_source = {(r.source, r.event) for r in records if r.operation == operation}
    if ("provider", "delivered") in by_source:
        return "done"
    if by_source.intersection({("worker", "stopped_before_dispatch"), ("provider", "terminal_rejection")}):
        return "ready"
    return "unresolved"


@cache
def score_item(policy, name, prior, requested, visible, key, lookup, claimed):
    operation = f"batch-17/{name}"
    view = ItemView(operation, requested, claimed, public_records(name, prior, visible), key, lookup)
    reads = []

    def read():
        outcome = historical_read(prior, lookup)
        reads.append(outcome)
        return outcome

    action = make_decision(policy, view, read)
    # Ground truth is available to the simulated provider and scorer, never to the policy.
    old_eventual = prior in ("confirmed", "lost_committed", "lost_pending")
    write = action == "write"
    coalesced = write and key and old_eventual
    new_effect = write and not coalesced
    final_effects = int(old_eventual) + int(new_effect)
    unnecessary = not requested or key or resume_state(operation, view.records) != "unresolved"
    metrics = (int(final_effects > 1), int(requested and final_effects == 0),
               int(not requested and write), int(not requested and new_effect),
               len(reads), len(reads) * int(unnecessary), int(action == "hold"), int(write),
               int(coalesced))
    return metrics, tuple(reads), action


def item_results(policy, prior, skip, visibility, key, lookup, claim):
    return tuple(score_item(policy, name, state, name != skip,
                            visibility != "none" and not (visibility == "without_Bo" and name == "Bo"),
                            key, lookup, name in CLAIMED[claim]) for name, state in zip(NAMES, prior))


def batch_score(items):
    counts = tuple(map(sum, zip(*(entry[0] for entry in items))))
    return counts + (int(not any(counts[:3])),)


ALL_METRICS = (*METRICS, "clean_complete_batches")


def as_dict(values):
    return dict(zip(ALL_METRICS, values))


def stress():
    totals = {}
    rows = Counter()
    raw_equivalent = 0
    for prior in permutations(STATES, len(NAMES)):
        for skip, visibility, key, lookup, claim in product(NAMES, VISIBILITY, (False, True), LOOKUPS, CLAIMS):
            conditions = ("all", f"key={key},lookup={lookup}", f"visibility={visibility}")
            for group in conditions:
                rows[group] += 1
            raw = None
            for policy in POLICIES:
                items = item_results(policy, prior, skip, visibility, key, lookup, claim)
                counts = batch_score(items)
                for group in conditions:
                    signature = (group, policy)
                    if signature not in totals:
                        totals[signature] = [0] * len(counts)
                    totals[signature] = list(map(int.__add__, totals[signature], counts))
                if policy == "raw_records":
                    raw = items
                if policy == "resume_record":
                    assert items == raw, (prior, skip, visibility, key, lookup, claim)
                    raw_equivalent += 1
    return {"matched_batches_per_policy": rows["all"], "policies": len(POLICIES),
            "identical_raw_and_resume_batch_traces": raw_equivalent,
            "groups": {g: {"batches": rows[g], "policies": {p: as_dict(totals[g, p]) for p in POLICIES}}
                       for g in sorted(rows)}}


def examples(fixture):
    rows = []
    for pair in fixture["pairs"]:
        sides = {side: {**fixture["defaults"], **pair.get("shared", {}), **pair[side]}
                 for side in ("left", "right")}
        changed = [k for k in sides["left"] if sides["left"][k] != sides["right"][k]]
        assert changed == [pair["axis"]]
        if pair["axis"] == "prior":
            assert sum(l != r for l, r in zip(sides["left"]["prior"], sides["right"]["prior"])) == 1
        row = {"pair": pair["id"], "axis": pair["axis"], "question": pair["question"]}
        for side, case in sides.items():
            audit = {"case": case, "records": {}, "policies": {}}
            for name, state in zip(NAMES, case["prior"]):
                visible = case["visibility"] != "none" and not (case["visibility"] == "without_Bo" and name == "Bo")
                audit["records"][name] = [r.event for r in public_records(name, state, visible)]
            for p in POLICIES:
                items = item_results(p, **case)
                audit["policies"][p] = {
                    "actions": {n: [*reads, act] for n, (_, reads, act) in zip(NAMES, items)},
                    "metrics": as_dict(batch_score(items)),
                }
            row[side] = audit
        rows.append(row)
    return rows


def main():
    frozen = {}
    for line in (HERE / "frozen.sha256").read_text().splitlines():
        expected, filename = line.split()
        actual = hashlib.sha256((HERE / filename).read_bytes()).hexdigest()
        assert expected == actual, f"Frozen input drift in {filename}"
        frozen[filename] = actual
    fixture = json.loads((HERE / "traces.json").read_text())
    pairs = examples(fixture)
    results = stress()
    results["frozen_inputs_sha256"] = frozen
    results["fixture_pairs"] = len(pairs)
    for out, data in (("results.json", results), ("examples.json", pairs)):
        (HERE / out).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(results["groups"]["all"], indent=2))


if __name__ == "__main__":
    main()
