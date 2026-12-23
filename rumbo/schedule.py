"""Read-only critical-path forecasts for a verified Rumbo snapshot."""
from bisect import bisect_right
from datetime import date
from graphlib import TopologicalSorter

from .core import fail, fields, identifier, integer


def _ordinal(value, name):
    if isinstance(value, str) and len(value) == 10:
        try:
            day = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if day.isoformat() == value:
                return day.toordinal()
    fail('BAD_INPUT', f'{name} must be a valid date in YYYY-MM-DD format')


class _Calendar:
    """Index working dates without enumerating days across long schedules."""

    def __init__(self, days_off, week=5):
        if not isinstance(days_off, list) or len(days_off) > 10000:
            fail('BAD_INPUT', 'days_off must be a list of at most 10000 dates')
        if type(week) is not int or not 5 <= week <= 7:
            fail('BAD_INPUT', 'workweek must be 5 (Monday to Friday), 6 (through Saturday) or 7 (every day)')
        self.week = week
        excluded = {_ordinal(day, f'days_off[{i}]') for i, day in enumerate(days_off)}
        self.excluded = sorted(day for day in excluded if (day - 1) % 7 < week)
        self.last = self.through(date.max.toordinal())

    def through(self, ordinal):
        """Count workdays up to and including ordinal. Day 1 is a Monday."""
        weeks, days = divmod(ordinal, 7)
        return weeks * self.week + min(days, self.week) - bisect_right(self.excluded, ordinal)

    def iso(self, index):
        # Take the first date with this count, before any trailing days off.
        low, high = 1, date.max.toordinal()
        while low < high:
            mid = (low + high) // 2
            if self.through(mid) < index:
                low = mid + 1
            else:
                high = mid
        return date.fromordinal(low).isoformat()


def _task_map(value, name, tasks):
    if not isinstance(value, dict):
        fail('BAD_INPUT', f'{name} must be an object keyed by task ID')
    for key in value:
        identifier(key, f'{name} task ID')
        if key not in tasks:
            fail('BAD_INPUT', f'Remove {key} from {name}. Use only unaccepted task IDs.')
    return value


def template(state):
    """List estimates the owner must supply. Never guess even one day."""
    keys = sorted(t['id'] for t in state['tasks'] if t['status'] != 'accepted')
    return {'contract': {'project_id': state['project_id'], 'revision': state['contract_revision']},
            'start': None, 'workdays': dict.fromkeys(keys)}


def _deadline_options(tasks, graph, first, releases, durations,
                      latest, finish, deadline, calendar):
    """Find the unique smallest extra set, or explain a fixed lower bound.

    A path can begin at any task's own earliest start (including a wait).
    Its tail length in workdays is the project finish minus that task's
    latest finish. A presently open task has no unfinished predecessors.
    Treating it as accepted can remove only paths starting at that task.
    """
    paths = {}
    successor = {}
    for key in graph:
        start = max(first, releases.get(key, first))
        paths[key] = start + durations[key] - 1 + finish - latest[key]
        for dep in graph[key]:
            if latest[dep] == latest[key] - durations[key]:
                successor.setdefault(dep, key)

    # An originally blocked task never becomes a second assumption. Even
    # after every open task is removed, its own start and duration count.
    fixed = [k for k in paths if tasks[k]['status'] == 'blocked']
    bound = max(fixed, key=paths.get, default=None)
    best = paths.get(bound)
    result = {'earliest_finish': calendar.iso(best) if best is not None else None}
    if best is not None and best > deadline:
        chain = [bound]
        while chain[-1] in successor:
            chain.append(successor[chain[-1]])
        result.update(status='out_of_reach', required_ids=None, limiting_path=chain,
                      shortfall_workdays=best - deadline)
    else:
        required = [key for key, end in paths.items() if end > deadline]
        target = max((end for end in paths.values() if end <= deadline), default=None)
        result.update(status='recoverable' if required else 'on_time', required_ids=required,
                      finish_with_required=calendar.iso(target) if target is not None else None)
    return result


def _timing(tasks, assumed, first, ready, durations):
    pending = tasks.keys() - assumed
    graph = {key: [dep for dep in tasks[key]['dependencies'] if dep in pending]
             for key in sorted(pending)}
    order = list(TopologicalSorter(graph).static_order())

    # All indices are inclusive. A predecessor occupies its entire final day.
    starts, finishes = {}, {}
    for key in order:
        after = max((finishes[dep] + 1 for dep in graph[key]), default=first)
        starts[key] = max(after, ready.get(key, first))
        finishes[key] = starts[key] + durations[key] - 1

    # Work backward from the earliest feasible finish, taking the tightest
    # successor constraint at each fork. Tied paths can all be critical.
    finish = max(finishes.values(), default=None)
    latest = dict.fromkeys(order, finish)
    for key in reversed(order):
        for dep in graph[key]:
            latest[dep] = min(latest[dep], latest[key] - durations[key])
    return graph, starts, finishes, latest, finish


def _slot_options(timing, durations, slots, first, pot=None):
    from .capacity import plan_options

    graph, starts, _, latest, finish = timing
    heads = {key: starts[key] - first for key in graph}
    tails = {key: finish - latest[key] for key in graph}
    lower, choices = plan_options(graph, heads, tails, durations, slots, pot)
    return graph, heads, lower, choices


def _slot_plan(timing, durations, slots, first, original=None, pot=None):
    from .capacity import reuse_slots

    graph, heads, lower, choices = _slot_options(timing, durations, slots, first, pot)
    rows = choices[0]
    # The fastest original plan need not compact best after removing work.
    # Keep both slot orders if refinement changed the original assignment.
    if original and rows and lower < max(end for _, end, _ in rows.values()):
        _, _, _, originals = _slot_options(original(), durations, slots, first, pot)
        for prior in originals:
            compact = reuse_slots(graph, heads, durations, prior)
            if max(v[1] for v in compact.values()) < max(v[1] for v in rows.values()):
                rows = compact
    return lower, rows


def _capacity(timing, durations, slots, first, deadline, calendar, original):
    graph, starts, _, _, _ = timing
    lower, rows = _slot_plan(timing, durations, slots, first, original)
    length = max((row[1] for row in rows.values()), default=0)
    if length and first + length - 1 > calendar.last:
        fail('BAD_INPUT', 'The proposed slot schedule extends beyond 9999-12-31. '
             'Use earlier dates, shorter estimates or more slots.')

    def last_day(days):
        return calendar.iso(first + days - 1) if days else None

    result = dict(slots=slots, lower_bound_workdays=lower, lower_bound_finish=last_day(lower),
                  workdays=length, finish=last_day(length), optimal=lower == length, tasks=[])
    for key in graph:
        start, end, lane = rows[key]
        result['tasks'].append(dict(id=key, slot=lane, start=calendar.iso(first + start),
                                    finish=last_day(end), workdays=durations[key],
                                    delay_workdays=first + start - starts[key]))
    if deadline is not None:
        available = deadline - first + 1
        result['deadline_margin_workdays'] = available - length if length else None
        if not length or length <= available:
            result['deadline_status'] = 'met'
        elif lower > available:
            result['deadline_status'] = 'impossible'
        else:
            result['deadline_status'] = 'unresolved'
    return result


def _window_omissions(graph, forced, optional, ready, durations, slots, first, deadline):
    """Smallest omission count for the nested release windows alone."""
    from heapq import heappop, heappush

    # Starting at each release date, all work that cannot begin earlier
    # has to fit before the deadline. When it doesn't, some eligible job
    # already in this window must go. Take the longest. By exchange that
    # saves at least as much work in every larger window we have yet to
    # visit, and removing it cannot spoil a tighter window already met.
    windows = {}
    for key in graph:
        if key not in forced:
            windows.setdefault(max(first, ready.get(key, first)), []).append(key)
    load = 0
    selected, available = set(forced), []
    for start in sorted(windows, reverse=True):
        for key in windows[start]:
            load += durations[key]
            if key in optional:
                heappush(available, (-durations[key], key))
        while load > slots * max(0, deadline - start + 1):
            # Fixed work alone was checked with all open tasks removed.
            _, key = heappop(available)
            selected.add(key)
            load -= durations[key]
    return selected


def _limited_options(tasks, assumed, graph, first, ready, durations, slots,
                     deadline, calendar, unlimited, current):
    """Find additional open-task assumptions, retaining uncertainty for large plans."""
    from itertools import combinations

    available = deadline - first + 1
    candidates = {k for k in graph if tasks[k]['status'] != 'blocked'}

    def option(ids, days):
        return dict(assume_ids=sorted(ids), workdays=days,
                    finish=calendar.iso(first + days - 1) if days else None)

    if current['deadline_status'] == 'met':
        return dict(status='on_time', count_lower_bound=0, minimum_count=0,
                    minimum_set_count=1, choices=[option([], current['workdays'])])

    # All trials share one plan's worth of proof search between them.
    from .capacity import allowance
    pot = allowance(1)

    def evaluate(extra):
        # Never promote an originally blocked task into the assumption set.
        if not extra:
            return current['lower_bound_workdays'], current['workdays']
        timing = _timing(tasks, assumed.union(extra), first, ready, durations)
        lower, rows = _slot_plan(timing, durations, slots, first,
                                 lambda: _timing(tasks, set(), first, ready, durations), pot)
        return lower, max((end for _, end, _ in rows.values()), default=0)

    lower, all_days = evaluate(candidates)
    if lower > available:
        return dict(status='out_of_reach', count_lower_bound=None, minimum_count=None,
                    minimum_set_count=0, choices=[], remaining_lower_bound_workdays=lower,
                    shortfall_workdays_at_least=lower - available)

    # Every path that is too long with unlimited slots is also too long
    # here. Its originally open first task must be absent from any solution.
    forced = set(unlimited['required_ids'])
    optional = candidates - forced
    selected = _window_omissions(graph, forced, optional, ready, durations, slots, first, deadline)
    bound = len(selected)
    if current['deadline_status'] == 'impossible':
        bound = max(1, bound)
    if len(graph) <= 8:
        # Each residual schedule has a proven optimum. Finish a whole
        # cardinality level so tied solutions are not labeled mandatory.
        for size in range(bound, len(candidates) + 1):
            winners = []
            for subset in combinations(sorted(optional), size - len(forced)):
                ids = forced.union(subset)
                days = all_days if ids == candidates else evaluate(ids)[1]
                if days <= available:
                    winners.append(option(ids, days))
            if winners:
                winners.sort(key=lambda row: (row['workdays'], row['assume_ids']))
                return dict(status='recoverable', count_lower_bound=size, minimum_count=size,
                            minimum_set_count=len(winners), choices=winners[:5])

    # Try the tight window selection, then sample prefixes of the longest
    # optional tasks. A failed trial can guide the next sample but cannot
    # prove that fewer assumptions would fail.
    best = option(candidates, all_days) if all_days <= available else None
    optional = sorted(optional, key=lambda k: (-durations[k], k))
    left, right = max(1, bound) - len(forced), len(optional) - 1
    if selected and selected != candidates:
        _, days = evaluate(selected)
        if days <= available:
            return dict(status='recoverable', count_lower_bound=bound, minimum_count=bound,
                        minimum_set_count=None, choices=[option(selected, days)])
    while left <= right:
        middle = (left + right) // 2
        ids = forced.union(optional[:middle])
        _, days = evaluate(ids)
        if days <= available:
            best = option(ids, days)
            right = middle - 1
        else:
            left = middle + 1
    # If a gap remains, try the smallest counts first. Spend a bounded
    # number of extra trials. Only raise the lower bound after ruling out
    # every group at that count, including those we tried earlier.
    if len(graph) <= 24:
        budget = 24
        stop = len(best['assume_ids']) if best else len(candidates) + 1
        for size in range(bound, stop):
            ruled_out = True
            for subset in combinations(optional, size - len(forced)):
                if not budget:
                    break
                ids = forced.union(subset)
                earliest, days = evaluate(ids)
                budget -= 1
                if days <= available:
                    best = option(ids, days)
                    break
                if earliest <= available:
                    ruled_out = False
            else:
                if ruled_out and bound == size:
                    bound += 1
                continue
            break
    if best is None:
        return dict(status='unresolved', count_lower_bound=bound, minimum_count=None,
                    minimum_set_count=None, choices=[])
    proved = bound if len(best['assume_ids']) == bound else None
    return dict(status='recoverable', count_lower_bound=bound, minimum_count=proved,
                minimum_set_count=None, choices=[best])


# Probabilists' Gauss Hermite rule, 15 points, weights normalized to sum to 1.
# Fixed constants (numpy.polynomial.hermite_e.hermegauss(15)), so the same
# inputs always give the same answer with no random numbers.
_HERMITE15 = (
    (-6.363947888829839, 8.589649899633252e-10),
    (-5.190093591304781, 5.975419597920599e-07),
    (-4.1962077112690155, 5.642146405189029e-05),
    (-3.2890824243987664, 0.001567357503549956),
    (-2.432436827009758, 0.017365774492137616),
    (-1.6067100690287297, 0.08941779539984437),
    (-0.799129068324548, 0.23246229360973225),
    (0.0, 0.31825951825951815),
    (0.799129068324548, 0.23246229360973225),
    (1.6067100690287297, 0.08941779539984437),
    (2.432436827009758, 0.017365774492137616),
    (3.2890824243987664, 0.001567357503549956),
    (4.1962077112690155, 5.642146405189029e-05),
    (5.190093591304781, 5.975419597920599e-07),
    (6.363947888829839, 8.589649899633252e-10),
)
_UNCERTAINTY_HORIZON = 4000


def _uncertainty_input(value):
    fields(value, set(), {'spread', 'shared'})
    out = {}
    for key, default, top in (('spread', 0.5, 2), ('shared', 0.3, 1)):
        number = value.get(key, default)
        if type(number) not in (int, float) or not 0 <= number <= top:
            fail('BAD_INPUT', f'uncertainty.{key} must be a number from 0 through {top}')
        out[key] = number
    return out


_TAIL = 1e-8


def _duration_mass(estimate, spread, shared, z):
    """Whole workday durations for one estimate, given the shared factor z.

    An estimate of n workdays is read as continuous work in (n - 1, n]: a
    lognormal with median n - 0.5, rounded up. With no spread this is
    exactly n, so the forecast reduces to the plan. Returns the first
    duration and the probabilities from there on; tails below _TAIL are
    folded into the end bins.
    """
    from math import ceil, exp, floor, log, sqrt
    from statistics import NormalDist

    median = (estimate - 0.5) * exp(spread * sqrt(shared) * z)
    own = spread * sqrt(1 - shared)
    if own == 0:
        return max(1, ceil(median)), [1.0]
    normal, centre = NormalDist(), log(median)
    width = normal.inv_cdf(1 - _TAIL) * own
    low = max(1, floor(median * exp(-width)))
    high = max(low, ceil(median * exp(width)))
    mass, before = [], 0.0
    for k in range(low, high + 1):
        below = normal.cdf((log(k) - centre) / own)
        mass.append(below - before)
        before = below
    mass[-1] += 1.0 - before
    return low, mass


def _combine(curves, conservative):
    """Distribution function of the latest of several finishes, as (first index, values).

    Values are P(finish <= first + i); the function is 0 before and 1 after.
    Given the shared factor the tasks are independent, and finishes that share
    an ancestor are positively associated, so the product never overstates the
    chance that all are done (Kleindorfer 1971) and the smallest never
    understates it.
    """
    low = max(c[0] for c in curves)
    high = max(c[0] + len(c[1]) for c in curves)
    out = [1.0] * (high - low)
    for start, values in curves:
        offset = low - start
        for i in range(min(len(out), start + len(values) - low)):
            v = values[i + offset]
            out[i] = out[i] * v if conservative else min(out[i], v)
    return low, out


def _shift_add(begin, first_day, mass):
    """Finish distribution: start distribution (first index, values) plus a duration minus one."""
    low, values = begin
    probs, before = [], 0.0
    for v in values:
        probs.append(v - before)
        before = v
    probs.append(1.0 - before)
    base = low + first_day - 1
    finish = [0.0] * (len(probs) + len(mass) - 1)
    # Loop over the shorter list and add the longer one as a whole slice.
    outer, inner = (probs, mass) if len(probs) <= len(mass) else (mass, probs)
    width = len(inner)
    for s, p in enumerate(outer):
        if p > 1e-16:
            finish[s:s + width] = [a + p * q for a, q in zip(finish[s:s + width], inner)]
    total, cdf = 0.0, []
    for p in finish:
        total += p
        cdf.append(total)
    lead = 0
    while lead < len(cdf) and cdf[lead] < _TAIL:
        lead += 1
    end = lead
    while end < len(cdf) and cdf[end] <= 1 - _TAIL:
        end += 1
    # Values below _TAIL count as 0 and above 1 - _TAIL as 1.
    return base + lead, cdf[lead:end]


def _finish_curve(graph, offsets, durations, spread, shared, z):
    """P(project finish offset <= i) given the shared factor z, merging with products.

    Exact when no two inputs of a merge share an ancestor (see _reconverges);
    otherwise never above the true chance (Kleindorfer 1971).
    """
    curves = {}
    for key in TopologicalSorter(graph).static_order():
        first_day, mass = _duration_mass(durations[key], spread, shared, z)
        parents = [(curves[dep][0] + 1, curves[dep][1]) for dep in graph[key]]
        # Released at its date: the distribution function is a step there.
        begin = _combine(parents + [(offsets[key], [])], True)
        curves[key] = _shift_add(begin, first_day, mass)
    ends = [key for key in graph if not any(key in deps for deps in graph.values())]
    low, values = _combine([curves[key] for key in ends], True)
    return [0.0] * low + values + [1.0]


def _reconverges(graph):
    """True when some merge (a task, or the project end) has two inputs with a common ancestor."""
    ancestors = {}
    for key in TopologicalSorter(graph).static_order():
        seen = set()
        for dep in graph[key]:
            mine = ancestors[dep] | {dep}
            if seen & mine:
                return True
            seen |= mine
        ancestors[key] = seen
    ends = [key for key in graph if not any(key in deps for deps in graph.values())]
    seen = set()
    for key in ends:
        mine = ancestors[key] | {key}
        if seen & mine:
            return True
        seen |= mine
    return False


# A rank-1 lattice: point i has coordinate j at frac(i * 76**j / 1021 + shift).
# 76 is a primitive root of the prime 1021, so the first 1020 tasks get
# distinct coordinates. Fixed constants, no random numbers.
_LATTICE_POINTS, _LATTICE_GENERATOR, _LATTICE_TASKS = 1021, 76, 200
_GOLDEN = 0.6180339887498949


def _lattice_curve(graph, offsets, durations, spread, shared, nodes):
    """P(project finish offset <= i): Gauss Hermite over the shared factor, a fixed lattice over each task's own."""
    from math import ceil, exp, log, sqrt
    from statistics import NormalDist

    inverse = NormalDist().inv_cdf
    order = list(TopologicalSorter(graph).static_order())
    index = {key: i for i, key in enumerate(order)}
    parents = [[index[dep] for dep in graph[key]] for key in order]
    releases = [offsets[key] for key in order]
    n = _LATTICE_POINTS
    steps = [pow(_LATTICE_GENERATOR, j, n) for j in range(len(order))]
    own, common = spread * sqrt(1 - shared), spread * sqrt(shared)
    medians = [log(durations[key] - 0.5) for key in order]

    def sizes(shift):
        # exp(log median + own delay) for every point and task
        rows = []
        for i in range(n):
            row = []
            for j, step in enumerate(steps):
                u = ((i * step) % n + 0.5) / n + (shift * (j + 1)) % 1.0
                row.append(exp(medians[j] + own * inverse(u - 1.0 if u >= 1.0 else u)))
            rows.append(row)
        return rows

    if shared:
        # One point set for every value of the shared factor.
        copies = [(exp(common * z), weight, 0) for z, weight in nodes]
        fixed = sizes(0.0)
    else:
        # No shared factor: as many shifted copies of the lattice, equal weights.
        copies = [(1.0, 1.0, j + 1) for j in range(len(nodes))]
        fixed = None
    scale = 1.0 / sum(weight for _, weight, _ in copies)
    counts = {}
    for factor, weight, copy in copies:
        rows = fixed if fixed is not None else sizes(copy * _GOLDEN)
        add = scale * weight / n
        for row in rows:
            finish = []
            for j, size in enumerate(row):
                start = releases[j]
                for p in parents[j]:
                    if finish[p] >= start:
                        start = finish[p] + 1
                finish.append(start + max(1, ceil(size * factor)) - 1)
            end = max(finish)
            counts[end] = counts.get(end, 0.0) + add
    curve, total = [], 0.0
    for i in range(max(counts) + 1):
        total += counts.get(i, 0.0)
        curve.append(min(total, 1.0))
    return curve + [1.0]


def _uncertainty(options, graph, first, ready, durations, finish, deadline, calendar):
    """Likely (P50) and safe (P80) finishes and the chance of the deadline.

    Durations share one common delay factor (a one factor lognormal model).
    The shared factor is integrated with fixed Gauss Hermite points. Given
    it, a plan whose merges never join paths with a common ancestor is
    computed exactly by convolution and products ("exact"). Otherwise each
    task's own delay is integrated on a fixed rank-1 lattice ("lattice"),
    because the product rule would be too late there. No random numbers.
    """
    spread, shared = options['spread'], options['shared']
    result = dict(model='lognormal_shared_factor', spread=spread, shared=shared,
                  median_reading='an estimate of n workdays has median n - 0.5, rounded up')
    if not graph:
        return dict(result, status='computed', method='exact', likely_finish=None, safe_finish=None,
                    plan_chance=1.0, **({} if deadline is None else {'deadline_chance': 1.0}))
    from math import exp
    reach = sum(max(1, round((n - 0.5) * exp(4 * spread))) + 1 for n in durations.values())
    if reach > _UNCERTAINTY_HORIZON:
        return dict(result, status='not_computed',
                    reason=f'the spread of these estimates exceeds {_UNCERTAINTY_HORIZON} workdays')
    offsets = {key: max(0, ready.get(key, first) - first) for key in graph}
    lengths = {key: durations[key] for key in graph}
    # The four outermost points carry 1.2e-6 of the weight in all; leave them out.
    nodes = _HERMITE15[2:-2]
    if spread == 0 or not _reconverges(graph):
        method = 'exact'
        if spread == 0 or shared == 0:
            nodes = ((0.0, 1.0),)
        scale = 1.0 / sum(weight for _, weight in nodes)
        curve = []
        for z, weight in nodes:
            one = _finish_curve(graph, offsets, lengths, spread, shared, z)
            if len(curve) < len(one):
                curve.extend([curve[-1] if curve else 0.0] * (len(one) - len(curve)))
            for i in range(len(curve)):
                curve[i] += scale * weight * (one[i] if i < len(one) else 1.0)
    elif len(graph) > _LATTICE_TASKS:
        return dict(result, status='not_computed',
                    reason=f'more than {_LATTICE_TASKS} open tasks with shared paths')
    else:
        method = 'lattice'
        curve = _lattice_curve(graph, offsets, lengths, spread, shared, nodes)

    def chance(offset):
        return 0.0 if offset < 0 else round(min(1.0, curve[offset] if offset < len(curve) else 1.0), 3)

    def quantile(level):
        index = next((i for i, v in enumerate(curve) if v >= level - 1e-9), len(curve) - 1)
        return calendar.iso(first + index) if first + index <= calendar.last else None, index + 1

    likely, likely_days = quantile(0.5)
    safe, safe_days = quantile(0.8)
    result.update(status='computed', method=method, likely_finish=likely, likely_workdays=likely_days,
                  safe_finish=safe, safe_workdays=safe_days, plan_chance=chance(finish - first))
    if deadline is not None:
        result['deadline_chance'] = chance(deadline - first)
    return result


def forecast(state, spec, *, assumed_ids=(), deadline_options=False, slots=None):
    """Apply calendar constraints, assuming independent work runs in parallel.

    Validate estimates against the original snapshot even when previewing a
    set of ready tasks as already accepted. Calculate a separate feasible
    assignment when a simultaneous task limit is given.
    """
    if isinstance(spec, dict) and any(not isinstance(key, str) for key in spec):
        fail('BAD_INPUT', 'Schedule fields must be strings')
    fields(spec, {'start', 'workdays'},
           {'days_off', 'not_before', 'deadline', 'contract', 'minimum_workdays', 'workweek',
            'uncertainty', 'cost_per_workday'})
    if slots is not None:
        if type(slots) is not int or not 1 <= slots <= 100:
            fail('BAD_INPUT', 'Use a whole number of simultaneous tasks from 1 through 100 for --slots.')
    if 'contract' in spec:
        contract = spec['contract']
        fields(contract, {'project_id', 'revision'})
        identifier(contract['project_id'], 'contract.project_id')
        integer(contract['revision'], 'contract.revision')
        if (contract['project_id'] != state['project_id']
                or contract['revision'] != state['contract_revision']):
            fail('BAD_INPUT', 'Different project or contract revision. Refresh --schedule-template '
                 'and check the estimates against this contract.')
    calendar = _Calendar(spec.get('days_off', []), spec.get('workweek', 5))
    spread = _uncertainty_input(spec['uncertainty']) if 'uncertainty' in spec else None
    first = calendar.through(_ordinal(spec['start'], 'start') - 1) + 1
    deadline = None
    if 'deadline' in spec:
        deadline = calendar.through(_ordinal(spec['deadline'], 'deadline'))
    if deadline_options and ('deadline' not in spec or spec['deadline'] < spec['start']):
        fail('BAD_INPUT', 'Deadline options need a deadline on or after the requested start date.')

    tasks = {t['id']: t for t in state['tasks'] if t['status'] != 'accepted'}
    durations = _task_map(spec['workdays'], 'workdays', tasks)
    missing = sorted(tasks.keys() - durations.keys())
    if missing:
        fail('BAD_INPUT', 'Provide workdays for ' + ', '.join(missing))
    for key, value in durations.items():
        integer(value, f'workdays.{key} (positive whole days)', maximum=calendar.last)
    if 'minimum_workdays' in spec:
        if deadline is None or spec['deadline'] < spec['start']:
            fail('BAD_INPUT', 'minimum_workdays needs a deadline on or after the start date.')
        floors = dict(durations)
        minimums = _task_map(spec['minimum_workdays'], 'minimum_workdays', tasks)
        for key, value in minimums.items():
            integer(value, f'minimum_workdays.{key} (1 through {durations[key]})', maximum=durations[key])
            floors[key] = value
    costs = None
    if 'cost_per_workday' in spec:
        if 'minimum_workdays' not in spec:
            fail('BAD_INPUT', 'cost_per_workday needs minimum_workdays.')
        costs = _task_map(spec['cost_per_workday'], 'cost_per_workday', tasks)
        for key, value in costs.items():
            if key not in minimums:
                fail('BAD_INPUT', f'Remove {key} from cost_per_workday or give it a minimum_workdays.')
            integer(value, f'cost_per_workday.{key} (1 through 1000000)', maximum=1000000)
        missing = sorted(minimums.keys() - costs.keys())
        if missing:
            fail('BAD_INPUT', 'Provide cost_per_workday for ' + ', '.join(missing))
    releases = _task_map(spec.get('not_before', {}), 'not_before', tasks)
    ready = {key: calendar.through(_ordinal(day, f'not_before.{key}') - 1) + 1
             for key, day in releases.items()}

    if not isinstance(assumed_ids, (tuple, list)):
        fail('BAD_INPUT', 'Supply a sequence of ready task IDs')
    assumed = {identifier(key, 'assumed task ID') for key in assumed_ids}
    for key in sorted(assumed):
        if key not in tasks or tasks[key]['status'] == 'blocked':
            fail('BAD_INPUT', f'Choose a ready task instead of {key}')
    timing = _timing(tasks, assumed, first, ready, durations)
    graph, starts, finishes, latest, finish = timing
    for key, end in finishes.items():
        if end > calendar.last:
            fail('BAD_INPUT', f'{key} would finish after 9999-12-31. '
                 'Use earlier dates or shorten the estimates.')

    result = {
        'start': spec['start'],
        'finish': calendar.iso(finish) if graph else None,
        'workdays': finish - first + 1 if graph else 0,
        'critical_ids': [key for key in graph if latest[key] == finishes[key]],
        'tasks': [{'id': key, 'start': calendar.iso(starts[key]),
                   'finish': calendar.iso(finishes[key]), 'workdays': durations[key],
                   'slack_workdays': latest[key] - finishes[key]} for key in graph],
    }
    if 'deadline' in spec:
        result['deadline'] = spec['deadline']
        margin = result['deadline_margin_workdays'] = deadline - finish if graph else None
        if graph and margin >= 0:
            # The last day each task can start with the rest on plan and the deadline still met.
            for row in result['tasks']:
                key = row['id']
                row['latest_start'] = calendar.iso(latest[key] + margin - durations[key] + 1)
        if deadline_options:
            result['deadline_options'] = _deadline_options(
                tasks, graph, first, ready, durations, latest, finish, deadline, calendar)
    if spread is not None:
        result['uncertainty'] = _uncertainty(spread, graph, first, ready, durations, finish,
                                             deadline, calendar)
    if slots is not None:
        def original():
            return _timing(tasks, set(), first, ready, durations)
        result['capacity'] = _capacity(timing, durations, slots, first, deadline, calendar,
                                       original if assumed else None)
        if deadline_options:
            result['capacity']['deadline_options'] = _limited_options(
                tasks, assumed, graph, first, ready, durations, slots, deadline, calendar,
                result['deadline_options'], result['capacity'])
    if 'minimum_workdays' in spec:
        from .compression import compression

        # Only explicit release dates survive a change in task length.
        # Recompute predecessor finishes for each comparison.
        offsets = {k: max(0, ready.get(k, first) - first) for k in graph}

        def day(length):
            return calendar.iso(first + length - 1) if length else None

        inputs = graph, offsets, durations, floors, deadline - first + 1, day
        result['compression'] = compression(*inputs, costs=costs)
        if slots is not None:
            capacity = result['capacity']
            capacity['compression'] = compression(*inputs, slots=capacity['tasks'], costs=costs)
    return result
