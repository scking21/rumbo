"""Retrieve one owner's next actionable task from an append-only decision log."""

import bisect
import random


def _answer(row):
    if row is None:
        return {"action": "idle"}
    if row[3] == "conflict":
        return {"action": "clarify", "task": row[1], "options": row[5]}
    return {"action": "work", "task": row[1], "step": row[5]}


class Scan:
    """Keep the supplied raw log. A query visits each task's latest live revision."""

    def __init__(self, log):
        self.log = log

    def update(self, events):
        self.log.extend(events)

    def query(self, owner):
        retracted = set()
        seen = set()
        winner = None
        best = None
        for pos in range(len(self.log) - 1, -1, -1):
            row = self.log[pos]
            if row[0] == "retract":
                retracted.add(row[1])
                continue
            task = row[1]
            if pos in retracted or task in seen:
                continue
            seen.add(task)
            if row[2] == owner and row[3] in ("ready", "conflict"):
                key = (-row[4], task)
                if best is None or key < best:
                    best, winner = key, row
        return _answer(winner)


class Index:
    """Maintain sorted (priority, task) pairs for each owner and actionable status."""

    def __init__(self, log):
        self.log = []
        self.retracted = set()
        self.history = {}
        self.by_owner_status = {}
        self.update(log)

    def _bucket(self, row):
        return self.by_owner_status.setdefault((row[2], row[3]), [])

    def update(self, events):
        for row in events:
            pos = len(self.log)
            self.log.append(row)
            if row[0] == "retract":
                target = row[1]
                task = self.log[target][1]
                self.retracted.add(target)
                stack = self.history[task]
                if not stack or target != stack[-1]:
                    continue
                previous = self.log[target]
                while stack and stack[-1] in self.retracted:
                    stack.pop()
            else:
                task = row[1]
                stack = self.history.setdefault(task, [])
                previous = self.log[stack[-1]] if stack else None
                stack.append(pos)
            if previous is not None and previous[3] in ("ready", "conflict"):
                bucket = self._bucket(previous)
                key = (-previous[4], task)
                bucket.pop(bisect.bisect_left(bucket, key))
            if stack:
                current = self.log[stack[-1]]
                if current[3] in ("ready", "conflict"):
                    bisect.insort(self._bucket(current), (-current[4], task))

    def query(self, owner):
        heads = []
        for status in ("ready", "conflict"):
            bucket = self.by_owner_status.get((owner, status))
            if bucket:
                heads.append(bucket[0])
        if not heads:
            return _answer(None)
        task = min(heads)[1]
        return _answer(self.log[self.history[task][-1]])


def baseline(case):
    return Scan(case["log"]).query(case["owner"])


def candidate(case):
    return Index(case["log"]).query(case["owner"])


OWNERS = ("Aya", "Ben", "Cy", "Di", "Eli", "Fen", "Gus", "Hal", "Ira", "Jo")
OBJECTS = ("invoice", "plan", "proof", "brief", "roster", "record", "sample", "ticket")
VERBS = ("review", "file", "release", "return", "hold", "archive", "check", "copy")
FAMILIES = ("reopen", "transfer", "invalidate", "rollback", "crowded", "unanswered",
            "resolve_conflict", "rollback_gap", "priority_tie")


def step(rng):
    return rng.choice(VERBS) + " " + rng.choice(OBJECTS)


def revision(rng, task, owner, status, priority):
    value = None
    if status == "ready":
        value = step(rng)
    if status == "conflict":
        obj = rng.choice(OBJECTS)
        value = [verb + " " + obj for verb in rng.sample(VERBS, 2)]
    return ["set", task, owner, status, priority, value]


def generate(seed):
    rng = random.Random(seed)
    family = rng.choice(FAMILIES)
    owner, other = rng.sample(OWNERS, 2)
    query_owner = owner
    size = rng.randint(26, 42) if family == "crowded" else rng.randint(3, 9)
    tasks = ["T%03d" % n for n in rng.sample(range(1000), size + 2)]
    task, reserve_task = tasks[:2]
    high = rng.randrange(4, 10)
    old = revision(rng, task, owner, "ready", high)
    ready = revision(rng, task, owner, "ready", high)
    moved = revision(rng, task, other, "ready", high)
    conflict = revision(rng, task, owner, "conflict", high)
    closed = revision(rng, task, owner, rng.choice(("done", "waiting")), high)
    invalid = revision(rng, task, owner, "invalid", high)

    # Specify the surviving focal decision by construction. References in an undo
    # below are chain-local until unrelated, order-preserving edits are interleaved.
    focus = [old, ready]
    winning = ready
    if family == "reopen":
        focus = [old, closed, ready]
    elif family == "transfer":
        focus = [old, moved]
        query_owner = rng.choice((owner, other))
        winning = moved if query_owner == other else None
    elif family == "invalidate":
        focus, winning = [old, invalid], None
    elif family == "rollback":
        focus, winning = [old, rng.choice((moved, conflict, invalid)), ["undo", 1]], old
    elif family == "unanswered":
        focus, winning = [old, conflict], conflict
    elif family == "resolve_conflict":
        focus = [conflict, ready]
    elif family == "rollback_gap":
        focus = [old, conflict, moved, ["undo", 1], ["undo", 2]]
        winning = old

    reserve_status = rng.choice(("ready", "ready", "conflict", "waiting", "invalid"))
    reserve = revision(rng, reserve_task, query_owner, reserve_status, 2)
    if family == "priority_tie":
        reserve = revision(rng, reserve_task, query_owner, "conflict", high)
        winning = ready if task < reserve_task else reserve
    if winning is None and reserve[3] in ("ready", "conflict"):
        winning = reserve

    chains = [focus, [reserve]]
    for noise_task in tasks[2:]:
        last_owner = rng.choice(OWNERS)
        status = rng.choice(("ready", "conflict", "done", "invalid", "waiting"))
        if last_owner == query_owner:
            # Tombstones and handoffs challenge owner-only filters, even if no
            # other task survives. The reserve is the only eligible fallback.
            status = rng.choice(("done", "invalid", "waiting"))
        noise = []
        if rng.random() < 0.45:
            noise.append(revision(rng, noise_task, query_owner, "ready", high + 1))
        noise.append(revision(rng, noise_task, last_owner, status, rng.randrange(12)))
        chains.append(noise)

    positions = [[] for _ in chains]
    live = list(range(len(chains)))
    log = []
    while live:
        ix = rng.randrange(len(live))
        chain_id = live[ix]
        chain = chains[chain_id]
        offsets = positions[chain_id]
        row = chain[len(offsets)]
        if row[0] == "undo":
            row = ["retract", offsets[row[1]]]
        offsets.append(len(log))
        log.append(row)
        if len(offsets) == len(chain):
            live.pop(ix)

    if winning is None:
        gold = {"action": "idle"}
    elif winning[3] == "ready":
        gold = {"action": "work", "task": winning[1], "step": winning[5]}
    else:
        gold = {"action": "clarify", "task": winning[1], "options": winning[5]}
    return {"owner": query_owner, "log": log}, gold, family


def trial(seed):
    case, gold, family = generate(seed)
    return {"case": case, "gold": gold, "baseline": baseline(case),
            "candidate": candidate(case), "slice": family}
