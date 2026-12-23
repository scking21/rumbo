"""Workday schedules with a finite number of interchangeable slots.

Use integer workdays from zero and half-open intervals internally. No wall clock,
external solver, random seed or iteration over the calendar is needed. Searches
that try to prove an unproved plan optimal stop after a fixed count of steps, so
the same input always gives the same answer on any machine.
"""

from bisect import bisect_left


def _lower_bound(heads, tails, durations, slots):
    # A job cannot start before its head, or end less than its tail before
    # the project finish. For a group sharing those limits, its entire load
    # must fit in the window between them, across at most 'slots' workers.
    bound = max((heads[k] + durations[k] + tails[k] for k in heads), default=0)
    by_tail = sorted(heads, key=tails.get, reverse=True)
    for start in set(heads.values()):
        load = 0
        for k in by_tail:
            if heads[k] >= start:
                load += durations[k]
                bound = max(bound, start + (load + slots - 1) // slots + tails[k])

    # Among the longest m jobs some slot gets at least ceil(m / slots).
    # Even the lightest such subset has to fit on that one slot.
    sums = [0]
    for n, length in enumerate(sorted((durations[k] for k in heads), reverse=True), 1):
        sums.append(sums[-1] + length)
        count = (n + slots - 1) // slots
        bound = max(bound, sums[n] - sums[n - count])
    return bound


def _reserve(intervals, start, end):
    """Book a free gap, joining any reservations touching either end."""
    i = bisect_left(intervals, (start,))
    if i and intervals[i - 1][1] == start:
        i -= 1
        start = intervals.pop(i)[0]
    if i < len(intervals) and intervals[i][0] == end:
        end = intervals.pop(i)[1]
    intervals.insert(i, (start, end))


def _gap(lanes, earliest, length):
    """Find the first free interval on any slot, breaking ties by slot."""
    best = None
    for lane, intervals in enumerate(lanes):
        start = earliest
        for left, right in intervals:
            if start + length <= left:
                break
            if start < right:
                start = right
        if start == earliest:
            return start, lane
        if best is None or start < best[0]:
            best = start, lane
    return best


def _list_plan(graph, successors, heads, tails, durations, slots, rule):
    # Each row is (start, end, one-based slot). Reserving time for a
    # later task can leave an earlier gap open for independent work.
    rows = {}
    lanes = [[] for _ in range(slots)]

    # Keep each eligible job's earliest start current. A predecessor is
    # processed once, when it receives its slot, even if that is far ahead.
    remaining = {key: len(deps) for key, deps in graph.items()}
    earliest = dict(heads)
    ready = {key for key in graph if not remaining[key]}

    def candidates():
        # Equal releases and lengths share the same first gap until
        # the next booking. The key still breaks ties between jobs.
        gaps = {}
        for key in ready:
            pair = earliest[key], durations[key]
            if pair not in gaps:
                gaps[pair] = _gap(lanes, *pair)
            start, lane = gaps[pair]
            yield rule(start, durations[key], tails[key]), key, start, lane

    while len(rows) < len(graph):
        _, key, start, lane = min(candidates())
        end = start + durations[key]
        _reserve(lanes[lane], start, end)
        rows[key] = (start, end, lane + 1)
        ready.remove(key)
        for child in successors[key]:
            earliest[child] = max(earliest[child], end)
            remaining[child] -= 1
            if not remaining[child]:
                ready.add(child)
    return rows


def _two_slots(heads, durations, lower, upper):
    """Prove the earliest finish for independent jobs on two slots, when bounded."""
    # Bit positions are amounts of work, never calendar dates. Limit the
    # total bits saved for backtracking, including the largest intermediate.
    if len(heads) * (1 + sum(durations[k] for k in heads)) > 8_000_000:
        return None
    order = sorted(heads, key=lambda k: (-heads[k], k))

    def layers(limit):
        # On one slot the jobs released at or after r must fit between
        # r and limit. This is also sufficient: pack in descending release
        # order from the end. Each bit x represents x days on slot one,
        # leaving exactly total - x on slot two.
        history = [1]
        total = 0
        for k in order:
            size = durations[k]
            total += size
            room = min(total, limit - heads[k])
            if total > 2 * room:
                return None
            bits = history[-1] | (history[-1] << size)
            # Keep just the inclusive range [total - room, room].
            bits &= (1 << (room + 1)) - (1 << (total - room))
            if not bits:
                return None
            history.append(bits)
        return history

    chosen = None
    while lower < upper:
        limit = (lower + upper) // 2
        history = layers(limit)
        if history is None:
            lower = limit + 1
        else:
            upper, chosen = limit, history
    if chosen is None:
        # The caller already has a plan at the initial upper bound.
        return lower, None

    # Reconstruct from earliest release forward. Compact each slot to
    # start as soon as allowed instead of retaining any deliberate waits.
    load = chosen[-1].bit_length() - 1
    free, rows = [0, 0], {}
    for k, prior in zip(reversed(order), reversed(chosen[:-1])):
        lane = 1 if (prior >> load) & 1 else 0
        start = max(free[lane], heads[k])
        free[lane] = start + durations[k]
        rows[k] = start, free[lane], lane + 1
        if lane == 0:
            load -= durations[k]
    return lower, rows


class _Spent(Exception):
    """A search used its whole step budget before it finished."""


# Fixed step budgets keep answers identical across machines and loads.
_STEPS = 20_000      # assignment and exact search nodes per plan
_ROUNDS = 60         # local search rounds per plan
_ENERGY = 200_000    # task and window pairs examined by energetic reasoning
_DEPTH = 300         # deepest recursion the exact searches may use
_SMALL = 8           # up to this many tasks the exact search runs to the end


def _exact(graph, heads, tails, durations, slots, lower, best, budget=None):
    # Enumerate chronological start orders (dependencies first). For each
    # order start the next task as early as free capacity, predecessors and
    # that order allow. Slot availability is the slots-th largest
    # earlier finish (padded with zeroes). Moving earlier jobs forward
    # cannot increase it. This includes deliberately idle slots.
    #
    # Two partial plans with the same started tasks, the same slot free
    # times and the same finishes still gating unstarted work have the same
    # futures, so explore each once. No later task may start before the
    # latest start, so earlier times count as that start. Skipping a repeat
    # or a hopeless branch never changes which plans are found, or in what
    # order. Return the best plan, its finish and whether it is proved.
    keys = list(graph)
    count = len(keys)
    position = {key: i for i, key in enumerate(keys)}
    parents = [[position[p] for p in graph[key]] for key in keys]
    needs, gates = [0] * count, [0] * count
    for i, group in enumerate(parents):
        for p in group:
            needs[i] |= 1 << p
            gates[p] |= 1 << i
    size = [durations[key] for key in keys]
    head = [heads[key] for key in keys]
    tail = [tails[key] for key in keys]
    full = (1 << count) - 1
    finish = max(row[1] for row in best.values())
    rows = [None] * count
    free = [0] * slots
    seen = set()
    found = None

    def visit(done, previous, work):
        nonlocal finish, found
        if done == full:
            finish, found = max(free), list(rows)
            return
        if budget is not None:
            budget[0] -= 1
            if budget[0] < 0:
                raise _Spent
        times = [max(time, previous) for time in free]
        # Each slot ends no earlier than its free time plus its new work.
        if (sum(times) + work + slots - 1) // slots >= finish:
            return
        gating = tuple((i, rows[i][1]) for i in range(count)
                       if done >> i & 1 and gates[i] & ~done and rows[i][1] > previous)
        state = done, tuple(sorted(times)), previous, gating
        if state in seen:
            return
        available = min(free)
        slot = free.index(available)
        for i in range(count):
            if finish == lower:
                return
            if done >> i & 1 or needs[i] & ~done:
                continue
            start = max([available, previous, head[i]] + [rows[p][1] for p in parents[i]])
            end = start + size[i]
            if end + tail[i] >= finish:
                continue
            rows[i] = start, end, slot + 1
            free[slot] = end
            visit(done | 1 << i, start, work - size[i])
            free[slot] = available
            rows[i] = None
        seen.add(state)

    try:
        visit(0, 0, sum(size))
        proved = True
    except _Spent:
        proved = False
    if found is not None:
        best = {key: found[i] for i, key in enumerate(keys)}
    return best, finish, proved


def _independent(heads, durations, slots, lower, upper, budget):
    """Search for the earliest finish of independent jobs on any number of slots."""
    # A slot's jobs fit by a finish limit exactly when, for each release r
    # among them, the work released at r or later fits between r and the
    # limit: pack backward from the limit, latest releases first. Run in
    # release order, the same jobs then finish in time. Assign jobs in
    # descending release order. Slots with equal loads are interchangeable,
    # and a failed (job, loads) state fails again however it is reached.
    jobs = sorted(heads, key=lambda k: (-heads[k], -durations[k], k))
    total = len(jobs)

    def fits(limit):
        failed = set()
        joined = [0] * total

        def visit(i, loads):
            if i == total:
                return True
            if (i, loads) in failed:
                return False
            budget[0] -= 1
            if budget[0] < 0:
                raise _Spent
            key = jobs[i]
            room = limit - heads[key] - durations[key]
            tried = None
            # Try the fullest slot that still fits first.
            for j in range(slots - 1, -1, -1):
                load = loads[j]
                if load == tried or load > room:
                    continue
                tried = joined[i] = load
                after = sorted(loads[:j] + (load + durations[key],) + loads[j + 1:])
                if visit(i + 1, tuple(after)):
                    return True
            failed.add((i, loads))
            return False

        if not visit(0, (0,) * slots):
            return None
        loads, members = [0] * slots, [[] for _ in range(slots)]
        for i, key in enumerate(jobs):
            lane = loads.index(joined[i])
            loads[lane] += durations[key]
            members[lane].append(key)
        rows = {}
        for lane, keys in enumerate(members):
            free = 0
            for key in reversed(keys):
                start = max(free, heads[key])
                free = start + durations[key]
                rows[key] = start, free, lane + 1
        return rows

    best = None
    try:
        while lower < upper:
            limit = (lower + upper) // 2
            rows = fits(limit)
            if rows is None:
                lower = limit + 1
            else:
                best, upper = rows, max(row[1] for row in rows.values())
    except _Spent:
        pass
    return lower, best


def _mix(turn, index):
    """A fixed, well spread integer for each search round and task."""
    value = (turn * 0x9E3779B1 + index * 0x85EBCA77 + 0x165667B1) & 0xFFFFFFFF
    value = ((value ^ value >> 15) * 0x2C1B3C6D) & 0xFFFFFFFF
    value = ((value ^ value >> 12) * 0x297A2D39) & 0xFFFFFFFF
    return value ^ value >> 15


def _search(graph, successors, heads, tails, durations, slots, lower, best, rounds):
    # Shift each start in the best plan by a fixed pseudo random amount,
    # replay that order forward, then justify it backward and forward again
    # (Valls, Ballestin and Quintanilla 2005). Keep any shorter plan.
    from heapq import heapify, heappop, heappush

    keys = list(graph)
    finish = max(row[1] for row in best.values())
    spread = max(1, sum(durations[k] for k in keys) // (2 * len(keys)))
    for turn in range(rounds):
        if finish == lower:
            break
        rank = {key: (best[key][0] + _mix(turn, i) % (2 * spread + 1) - spread, i)
                for i, key in enumerate(keys)}
        waiting = {key: len(graph[key]) for key in keys}
        heap = [(rank[key], key) for key in keys if not waiting[key]]
        heapify(heap)
        order = []
        while heap:
            key = heappop(heap)[1]
            order.append(key)
            for child in successors[key]:
                waiting[child] -= 1
                if not waiting[child]:
                    heappush(heap, (rank[child], child))
        rows = _replay(order, graph, heads, durations, slots)
        back = _replay(sorted(keys, key=lambda k: (-rows[k][1], -rows[k][0], rank[k])),
                       successors, tails, durations, slots)
        again = _replay(sorted(keys, key=lambda k: (-back[k][1], back[k][2], rank[k])),
                        graph, heads, durations, slots)
        for candidate in (rows, again):
            end = max(row[1] for row in candidate.values())
            if end < finish:
                best, finish = candidate, end
    return best


def _refutes(graph, successors, order, heads, tails, durations, slots, limit, budget):
    """True when energetic reasoning shows that no plan finishes by limit."""
    # Baptiste, Le Pape and Nuijten (2001). Each job runs inside [release,
    # due]. In any window a job must spend at least the overlap of its
    # earliest and latest placements. Too much required work refutes the
    # limit. A job that cannot fit beside the others' required work when
    # it starts at its release must start later, and symmetrically end
    # earlier. Dependencies pass every tightened date on.
    release = {key: heads[key] for key in graph}
    due = {key: limit - tails[key] for key in graph}
    while True:
        for key in order:
            release[key] = max([release[key]] + [release[p] + durations[p] for p in graph[key]])
        for key in reversed(order):
            due[key] = min([due[key]] + [due[c] - durations[c] for c in successors[key]])
        if any(release[k] + durations[k] > due[k] for k in order):
            return True
        firsts = sorted({release[k] for k in order} | {due[k] - durations[k] for k in order}
                        | {release[k] + durations[k] for k in order})
        lasts = sorted({due[k] for k in order} | {release[k] + durations[k] for k in order}
                       | {due[k] - durations[k] for k in order})
        changed = False
        for left in firsts:
            for right in lasts:
                if right <= left:
                    continue
                budget[0] -= 2 * len(order)
                if budget[0] < 0:
                    return False
                width = right - left
                need = {}
                for key in order:
                    size = durations[key]
                    part = min(size, width, release[key] + size - left, right - due[key] + size)
                    if part > 0:
                        need[key] = part
                load = sum(need.values())
                if load > slots * width:
                    return True
                for key in order:
                    # Room left for this job once the others take their share.
                    room = slots * width - load + need.get(key, 0)
                    size = durations[key]
                    if (release[key] <= left < right - room
                            and min(size, width, release[key] + size - left) > room):
                        release[key], changed = right - room, True
                    if (due[key] >= right > left + room
                            and min(size, width, right - due[key] + size) > room):
                        due[key], changed = left + room, True
                    if release[key] + size > due[key]:
                        return True
        if not changed:
            return False


def _shave(graph, successors, heads, tails, durations, slots, lower, upper, budget):
    """Raise the lower bound while energetic reasoning refutes it."""
    from graphlib import TopologicalSorter

    order = list(TopologicalSorter(graph).static_order())
    while lower < upper:
        if not _refutes(graph, successors, order, heads, tails, durations, slots, lower, budget):
            break
        lower += 1
    return lower


def _replay(order, graph, heads, durations, slots):
    """Reserve each job's earliest free gap in the given priority order."""
    rows = {}
    lanes = [[] for _ in range(slots)]
    for key in order:
        if any(p not in rows for p in graph[key]):
            return None  # A caller may supply unpropagated releases.
        earliest = max([heads[key]] + [rows[p][1] for p in graph[key]])
        start, lane = _gap(lanes, earliest, durations[key])
        end = start + durations[key]
        _reserve(lanes[lane], start, end)
        rows[key] = start, end, lane + 1
    return rows


def _refine(graph, successors, heads, tails, durations, slots, lower, best):
    # Pack backward from the end, putting each successor before its
    # predecessors. Use the resulting order only. A fresh forward replay
    # enforces the real release dates and can fill earlier gaps.
    finish = max(row[1] for row in best.values())
    for priority in (
        lambda k: (-heads[k] - durations[k], -heads[k], k),
        lambda k: (-heads[k], -durations[k], k),
        lambda k: (-best[k][1], -best[k][0], k),
        lambda k: (tails[k], -heads[k] - durations[k], k),
    ):
        backward = _replay(sorted(graph, key=priority), successors, tails, durations, slots)
        if backward is None:
            continue
        order = sorted(graph, key=lambda k: (-backward[k][1], backward[k][2]))
        rows = _replay(order, graph, heads, durations, slots)
        end = max(row[1] for row in rows.values())
        if end < finish:
            best, finish = rows, end
            if finish == lower:
                break
    return best


def plan(graph, heads, tails, durations, slots):
    """Return a proved lower bound and one concrete feasible schedule.

    The graph contains unfinished tasks only. Heads are earliest starts
    without resource limits. Tails count work on the longest remaining
    dependency path after each task. Durations may include previewed tasks.
    """
    lower, choices = plan_options(graph, heads, tails, durations, slots)
    return lower, choices[0]


def allowance(plans=1):
    """Search steps that several plans may share, as [search nodes, energy checks]."""
    return [_STEPS * plans, _ENERGY * plans]


def _draw(pot, index, cap):
    """Take at most one plan's share from a shared allowance."""
    share = min(cap, max(0, pot[index]))
    return [share], share


def plan_options(graph, heads, tails, durations, slots, pot=None):
    """Keep the prior slot order as a fallback for previews that remove jobs.

    Pot is an optional allowance shared by many plans, such as the trials
    behind deadline options. No single plan takes more than its own share.
    """
    if not graph:
        return 0, ({},)
    lower = _lower_bound(heads, tails, durations, slots)
    successors = {k: [] for k in graph}
    for key, deps in graph.items():
        for dep in deps:
            successors[dep].append(key)
    best, finish = None, None
    for rule in (
        lambda start, size, tail: (start, -size - tail, -tail),
        lambda start, size, tail: (-size - tail, start, -tail),
        lambda start, size, tail: (start, -tail, -size),
        lambda start, size, tail: (start, -size, -tail),
        lambda start, size, tail: (start, size, -tail),
    ):
        rows = _list_plan(graph, successors, heads, tails, durations, slots, rule)
        end = max(row[1] for row in rows.values())
        if finish is None or end < finish:
            best, finish = rows, end
        if finish == lower:
            return lower, (best,)
    independent = not any(graph.values())
    if len(graph) > _SMALL and slots == 2 and independent:
        exact = _two_slots(heads, durations, lower, finish)
        if exact is not None:
            bound, rows = exact
            return bound, (rows or best,)
    if len(graph) <= _SMALL:
        best = _exact(graph, heads, tails, durations, slots, lower, best)[0]
        lower = max(row[1] for row in best.values())
        return lower, (best,)

    # Larger plans: each step below runs only while a gap remains, within
    # a fixed step budget, and keeps a plan only when it finishes sooner.
    if pot is None:
        pot = allowance()
    budget, share = _draw(pot, 0, _STEPS)
    current = best
    try:
        if independent and not any(tails[k] for k in graph) and len(graph) <= _DEPTH:
            lower, rows = _independent(heads, durations, slots, lower, finish, budget)
            if rows is not None:
                current, finish = rows, max(row[1] for row in rows.values())
            if finish == lower:
                return lower, (current,)
        improved = _refine(graph, successors, heads, tails, durations, slots, lower, current)
        current = _search(graph, successors, heads, tails, durations, slots, lower, improved,
                          _ROUNDS)
        finish = max(row[1] for row in current.values())
        if finish > lower and len(graph) <= _DEPTH:
            current, finish, proved = _exact(graph, heads, tails, durations, slots, lower,
                                             current, budget)
            if proved:
                lower = finish
    finally:
        pot[0] -= share - max(0, budget[0])
    if finish > lower:
        budget, share = _draw(pot, 1, _ENERGY)
        lower = _shave(graph, successors, heads, tails, durations, slots, lower, finish, budget)
        pot[1] -= share - max(0, budget[0])
    if finish == lower:
        return lower, (current,)
    choices = [current]
    for rows in (improved, best):
        if all(rows != other for other in choices):
            choices.append(rows)
    return lower, tuple(choices)


def reuse_slots(graph, heads, durations, original):
    """Keep each worker's order while pulling surviving tasks forward.

    The original start order respects every remaining dependency. For each
    remaining task, both its predecessors and the preceding task in its
    slot finish no later than before. The original start is always feasible.
    """
    rows, free = {}, {}
    for key in sorted(graph, key=lambda k: original[k][0]):
        lane = original[key][2]
        after = max((rows[p][1] for p in graph[key]), default=0)
        start = max(heads[key], after, free.get(lane, 0))
        free[lane] = start + durations[key]
        rows[key] = start, free[lane], lane
    return rows
