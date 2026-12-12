"""Workday schedules with a finite number of interchangeable slots.

Use integer workdays from zero and half-open intervals internally. No wall clock,
external solver, random seed or iteration over the calendar is needed.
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


def _exact(graph, heads, tails, durations, slots, lower, best):
    # Enumerate chronological start orders (dependencies first). For each
    # order start the next task as early as free capacity, predecessors and
    # that order allow. Slot availability is the slots-th largest
    # earlier finish (padded with zeroes). Moving earlier jobs forward
    # cannot increase it. This includes deliberately idle slots.
    finish = max(row[1] for row in best.values())
    rows = {}
    free = [(0, i + 1) for i in range(slots)]

    def visit(previous, last):
        nonlocal best, finish
        if len(rows) == len(graph):
            best, finish = dict(rows), last
            return
        available, slot = min(free)
        for key in graph:
            if finish == lower:
                return
            if key in rows or not all(p in rows for p in graph[key]):
                continue
            start = max([available, previous, heads[key]] + [rows[p][1] for p in graph[key]])
            end = start + durations[key]
            if end + tails[key] >= finish:
                continue
            rows[key] = start, end, slot
            free[slot - 1] = end, slot
            visit(start, max(last, end))
            del rows[key]
            free[slot - 1] = available, slot

    visit(0, 0)
    return best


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


def plan_options(graph, heads, tails, durations, slots):
    """Keep the prior slot order as a fallback for previews that remove jobs."""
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
    if len(graph) > 8 and slots == 2 and not any(graph.values()):
        exact = _two_slots(heads, durations, lower, finish)
        if exact is not None:
            bound, rows = exact
            return bound, (rows or best,)
    if len(graph) <= 8:
        best = _exact(graph, heads, tails, durations, slots, lower, best)
        lower = max(row[1] for row in best.values())
    else:
        improved = _refine(graph, successors, heads, tails, durations, slots, lower, best)
        if improved is not best:
            return lower, (improved, best)
    return lower, (best,)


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
