"""Minimum total task-days to save while keeping all work in a fixed order."""
from graphlib import TopologicalSorter
from heapq import heappop, heappush


def _finish(order, graph, releases, lengths):
    ends = {}
    for key in order:
        after = max((ends[parent] for parent in graph[key]), default=0)
        ends[key] = max(after, releases[key]) + lengths[key]
    return max(ends.values(), default=0)


def _shorten(order, graph, releases, durations, floors, limit, costs=None):
    """Solve the unit-cost time/cost tradeoff on an acyclic project network.

    Each source-to-sink path longer than the deadline needs that many
    days saved. Count each task at its normal length on at most one path.
    Other paths can count only its floor. Their total excess is then a
    lower bound, even if the paths share tasks. Reroute earlier paths via
    reverse edges to make that bound tight. See docs/COMPRESSION.md.

    With costs, a task's normal-length edge may carry as many paths as its
    cost per day saved, and the total excess becomes the least total cost
    (the linear time/cost tradeoff, Fulkerson 1961). Each augmentation then
    pushes the path's bottleneck instead of one unit.
    """
    # Split each task into start/end events. Number events in topological
    # order, so the first longest distances need only one forward pass.
    source, sink = 0, 2 * len(order) + 1
    starts = {key: 2 * i + 1 for i, key in enumerate(order)}
    arcs = [[] for _ in range(sink + 1)]
    capacity = []
    weight = {key: 1 if costs is None else costs[key] for key in order}
    unlimited = sum(weight.values()) + 1

    def edge(u, v, days, count=unlimited):
        i = len(capacity)
        arcs[u].append((v, days, i))
        arcs[v].append((u, -days, i + 1))
        capacity.extend((count, 0))

    edge(source, sink, limit)
    for key, start in starts.items():
        end = start + 1
        edge(source, start, releases[key])
        for parent in graph[key]:
            edge(starts[parent] + 1, start, 0)
        edge(start, end, floors[key])
        if durations[key] > floors[key]:
            edge(start, end, durations[key], weight[key])
        edge(end, sink, 0)

    time = [0] * len(arcs)
    for u, edges in enumerate(arcs):
        for v, days, i in edges:
            if capacity[i]:
                time[v] = max(time[v], time[u] + days)

    bound = 0
    while True:
        # Slack on every residual edge is nonnegative. A shortest path
        # in slack therefore gives a longest path in original days. Update
        # all events, including those reachable through the sink.
        distance = [float('inf')] * len(arcs)
        distance[source] = 0
        previous = [None] * len(arcs)
        queue = [(0, source)]
        while queue:
            cost, u = heappop(queue)
            if cost != distance[u]:
                continue
            for v, days, i in arcs[u]:
                if capacity[i]:
                    candidate = cost + time[v] - time[u] - days
                    if candidate < distance[v]:
                        distance[v] = candidate
                        previous[v] = u, i
                        heappush(queue, (candidate, v))
        time = [t - d for t, d in zip(time, distance)]
        if time[sink] == limit:
            break
        # Each improving unit needs a normal-length edge. At most one
        # per flexible task, independent of how many days it could save.
        step, v = 1, sink
        if costs is not None:
            step = unlimited
            while v != source:
                v, i = previous[v]
                step = min(step, capacity[i])
            v = sink
        bound += step * (time[sink] - limit)
        while v != source:
            v, i = previous[v]
            capacity[i] -= step
            capacity[i ^ 1] += step

    # Gaps between event times respect floors, releases and dependencies.
    # Only a used normal-length edge can have a gap shorter than normal.
    lengths = {key: min(durations[key], time[start + 1] - time[start])
               for key, start in starts.items()}
    assert sum(weight[k] * (durations[k] - lengths[k]) for k in order) == bound
    return lengths


def compression(graph, releases, durations, floors, limit, day, slots=None, costs=None):
    """Return one minimum reduction, keeping any supplied slot order fixed.

    With a cost per workday saved for each shortenable task, also report the
    cheapest reduction and what one workday earlier or later would change,
    in task-days and in cost.
    """
    graph = {k: list(parents) for k, parents in graph.items()}
    if slots is not None:
        previous = {}
        for task in sorted(slots, key=lambda row: row['start']):
            key, slot = task['id'], task['slot']
            if slot in previous and previous[slot] not in graph[key]:
                graph[key].append(previous[slot])
            previous[slot] = key
    order = tuple(TopologicalSorter(graph).static_order())
    earliest = _finish(order, graph, releases, floors)
    normal = _finish(order, graph, releases, durations)
    result = dict(basis='dependencies' if slots is None else 'fixed_slot_order',
                  earliest_finish=day(earliest), changes=[])

    def least(target, weights=None):
        """Least total (task-days, or cost) for a finish by target; None if out of reach."""
        if earliest > target:
            return None, None
        if normal <= target:
            return 0, dict(durations)
        lengths = _shorten(order, graph, releases, durations, floors, target, weights)
        return sum((1 if weights is None else weights[k]) * (durations[k] - lengths[k])
                   for k in order), lengths

    def marginal(weights=None):
        here = least(limit, weights)[0]
        if here is None:
            return dict(one_day_earlier=None, one_day_later=None)
        sooner = least(limit - 1, weights)[0] if limit > 1 else None
        later = least(limit + 1, weights)[0]
        return dict(one_day_earlier=None if sooner is None else sooner - here,
                    one_day_later=here - later)

    extra = {}
    if costs is not None:
        # Opt in with costs, so output without them stays exactly as before.
        extra['marginal_workdays'] = marginal()
        weights = {k: costs.get(k, 1) for k in order}
        total, lengths = least(limit, weights)
        cheapest = dict(minimum_cost=total, changes=[], **{
            'cost_' + key: value for key, value in marginal(weights).items()})
        if lengths is not None:
            for key in sorted(order):
                if lengths[key] < durations[key]:
                    saved = durations[key] - lengths[key]
                    cheapest['changes'].append(dict(
                        id=key, from_workdays=durations[key], to_workdays=lengths[key],
                        cost_per_workday=weights[key], cost=weights[key] * saved))
            cheapest['reduction_workdays'] = sum(durations[k] - lengths[k] for k in order)
            cheapest['finish'] = day(_finish(order, graph, releases, lengths))
        else:
            cheapest.update(reduction_workdays=None, finish=None)
        extra['cheapest'] = cheapest
    if earliest > limit:
        return dict(result, status='out_of_reach', minimum_reduction_workdays=None,
                    finish=None, shortfall_workdays=earliest - limit, **extra)
    if normal <= limit:
        return dict(result, status='on_time', minimum_reduction_workdays=0, finish=day(normal), **extra)

    lengths = _shorten(order, graph, releases, durations, floors, limit)
    finish = _finish(order, graph, releases, lengths)
    assert finish == limit
    for key in sorted(order):
        if lengths[key] < durations[key]:
            result['changes'].append(dict(id=key, from_workdays=durations[key],
                                          to_workdays=lengths[key]))
    saved = sum(durations[k] - lengths[k] for k in order)
    return dict(result, status='recoverable', minimum_reduction_workdays=saved, finish=day(finish),
                **extra)
