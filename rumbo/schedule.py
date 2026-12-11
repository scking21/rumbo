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

    def __init__(self, days_off):
        if not isinstance(days_off, list) or len(days_off) > 10000:
            fail('BAD_INPUT', 'days_off must be a list of at most 10000 dates')
        excluded = {_ordinal(day, f'days_off[{i}]') for i, day in enumerate(days_off)}
        self.excluded = sorted(day for day in excluded if (day - 1) % 7 < 5)
        self.last = self.through(date.max.toordinal())

    def through(self, ordinal):
        """Count workdays up to and including ordinal. Day 1 is a Monday."""
        weeks, days = divmod(ordinal, 7)
        return weeks * 5 + min(days, 5) - bisect_right(self.excluded, ordinal)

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


def forecast(state, spec, *, assumed_ids=(), deadline_options=False):
    """Apply calendar constraints, assuming independent work runs in parallel.

    Validate estimates against the original snapshot even when previewing a
    set of ready tasks as already accepted. A deadline measures margin only.
    """
    if isinstance(spec, dict) and any(not isinstance(key, str) for key in spec):
        fail('BAD_INPUT', 'Schedule fields must be strings')
    fields(spec, {'start', 'workdays'}, {'days_off', 'not_before', 'deadline', 'contract'})
    if 'contract' in spec:
        contract = spec['contract']
        fields(contract, {'project_id', 'revision'})
        identifier(contract['project_id'], 'contract.project_id')
        integer(contract['revision'], 'contract.revision')
        if (contract['project_id'] != state['project_id']
                or contract['revision'] != state['contract_revision']):
            fail('BAD_INPUT', 'Different project or contract revision. Refresh --schedule-template '
                 'and check the estimates against this contract.')
    calendar = _Calendar(spec.get('days_off', []))
    first = calendar.through(_ordinal(spec['start'], 'start') - 1) + 1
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
    releases = _task_map(spec.get('not_before', {}), 'not_before', tasks)
    ready = {key: calendar.through(_ordinal(day, f'not_before.{key}') - 1) + 1
             for key, day in releases.items()}

    if not isinstance(assumed_ids, (tuple, list)):
        fail('BAD_INPUT', 'Supply a sequence of ready task IDs')
    assumed = {identifier(key, 'assumed task ID') for key in assumed_ids}
    for key in sorted(assumed):
        if key not in tasks or tasks[key]['status'] == 'blocked':
            fail('BAD_INPUT', f'Choose a ready task instead of {key}')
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
        if finishes[key] > calendar.last:
            fail('BAD_INPUT', f'{key} would finish after 9999-12-31. '
                 'Use earlier dates or shorten the estimates.')

    # Work backward from the earliest feasible finish, taking the tightest
    # successor constraint at each fork. Tied paths can all be critical.
    finish = max(finishes.values(), default=None)
    latest = dict.fromkeys(order, finish)
    for key in reversed(order):
        for dep in graph[key]:
            latest[dep] = min(latest[dep], latest[key] - durations[key])

    result = {
        'start': spec['start'],
        'finish': calendar.iso(finish) if order else None,
        'workdays': finish - first + 1 if order else 0,
        'critical_ids': [key for key in graph if latest[key] == finishes[key]],
        'tasks': [{'id': key, 'start': calendar.iso(starts[key]),
                   'finish': calendar.iso(finishes[key]), 'workdays': durations[key],
                   'slack_workdays': latest[key] - finishes[key]} for key in graph],
    }
    if 'deadline' in spec:
        result['deadline'] = spec['deadline']
        result['deadline_margin_workdays'] = deadline - finish if order else None
        if deadline_options:
            result['deadline_options'] = _deadline_options(
                tasks, graph, first, ready, durations, latest, finish, deadline, calendar)
    return result
