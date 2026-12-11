"""Explain current dependency blockers with exact, structural impact units.

This analysis describes one verified project snapshot.  It is not an effort
estimate, a probability, or a prediction that completing one task will cause
Rumbo (or the owner) to accept another task.
"""
from fractions import Fraction
from functools import cache

from .core import RumboError, identifier


def _fraction(value):
    """Use an unambiguous JSON representation for an exact Fraction."""
    return str(value.numerator) + '/' + str(value.denominator)


def _acceptance_scenario(tasks, blocked, if_accepted):
    """Project one simultaneous set of assumptions on the original task DAG."""
    assumed = {identifier(value, '--if-accepted task ID') for value in if_accepted}
    for task_id in sorted(assumed):
        if task_id not in tasks:
            raise RumboError('UNKNOWN_TASK', f'{task_id} is absent. Choose a current next_tasks ID.')
        status = tasks[task_id]['status']
        if status == 'accepted':
            raise RumboError('ALREADY_ACCEPTED', f'{task_id} is already accepted. Remove it from the preview.')
        if status == 'blocked':
            raise RumboError('DEPENDENCY_BLOCKED', f'{task_id} is blocked. Choose its open prerequisites first.')

    @cache
    def finish(task_id, projected):
        # The longest unfinished prerequisite chain sets the earliest round.
        # Each remaining task, including a newly freed one, needs its own turn.
        task = tasks[task_id]
        if task['status'] == 'accepted' or (projected and task_id in assumed):
            return 0
        return 1 + max((finish(dep, projected) for dep in task['dependencies']), default=0)

    unblocked = []
    remaining = []
    for task in blocked:
        missing = sorted(dep for dep in task['dependencies'] if finish(dep, True))
        if missing:
            remaining.append({'id': task['id'], 'missing_ids': missing,
                              'rounds': finish(task['id'], True) - 1})
        else:
            unblocked.append(task['id'])
    return {
        'assumed_ids': sorted(assumed),
        'newly_unblocked_ids': unblocked,
        'remaining': remaining,
        'rounds_before': max((finish(task_id, False) for task_id in tasks), default=0),
        'rounds_after': max((finish(task_id, True) for task_id in tasks), default=0),
    }


def analyze_impact(state, *, if_accepted=()):
    """Return a deterministic, read-only explanation of dependency impact.

    Every currently blocked task contributes one unit, split equally among its
    distinct first nonblocked, unaccepted prerequisites.  A prerequisite found
    through two sides of a diamond is therefore counted once for that blocked
    task.  Aggregated units measure structural downstream reach only.

    A sequence of open task IDs in if_accepted adds a separate scenario.
    Rankings and snapshot identity always describe the real project.
    """
    if not isinstance(if_accepted, (tuple, list)):
        raise RumboError('BAD_INPUT', 'Supply a sequence of --if-accepted task IDs')
    tasks = {task['id']: task for task in state['tasks']}
    blocked = sorted(
        (task for task in state['tasks'] if task['status'] == 'blocked'),
        key=lambda task: task['id'],
    )

    frontier_cache = {}

    def frontier(task_id):
        if task_id in frontier_cache:
            return frontier_cache[task_id]
        task = tasks[task_id]
        if task['status'] == 'accepted':
            result = frozenset()
        elif task['status'] != 'blocked':
            result = frozenset((task_id,))
        else:
            result = frozenset().union(*(frontier(dependency)
                                         for dependency in task['dependencies']))
        frontier_cache[task_id] = result
        return result

    frontier_by_blocked = {}
    blocked_rows = []
    for task in blocked:
        frontier_ids = sorted(frontier(task['id']))
        frontier_by_blocked[task['id']] = frontier_ids
        direct = [tasks[task_id] for task_id in task['dependencies']
                  if tasks[task_id]['status'] != 'accepted']
        blocked_rows.append({
            'id': task['id'],
            'title': task['title'],
            'status': task['status'],
            'direct_missing_prerequisites': [
                {'id': item['id'], 'title': item['title'], 'status': item['status']}
                for item in sorted(direct, key=lambda item: item['id'])
            ],
            'frontier_prerequisite_ids': frontier_ids,
        })

    allocations = {}
    for blocked_id, frontier_ids in frontier_by_blocked.items():
        if not frontier_ids:
            continue
        share = Fraction(1, len(frontier_ids))
        kind = 'sole' if len(frontier_ids) == 1 else 'shared'
        for task_id in frontier_ids:
            allocations.setdefault(task_id, []).append({
                'blocked_task_id': blocked_id,
                'share': share,
                'kind': kind,
            })

    totals = {
        task_id: sum((item['share'] for item in rows), Fraction(0, 1))
        for task_id, rows in allocations.items()
    }
    ranked_ids = sorted(totals, key=lambda task_id: (-totals[task_id], task_id))
    ranked_frontier = []
    rank_by_id = {}
    for rank, task_id in enumerate(ranked_ids, 1):
        rank_by_id[task_id] = rank
        task = tasks[task_id]
        rows = allocations[task_id]
        kinds = {item['kind'] for item in rows}
        ranked_frontier.append({
            'rank': rank,
            'id': task_id,
            'title': task['title'],
            'status': task['status'],
            'impact_units': _fraction(totals[task_id]),
            'downstream_reach': {
                'count': len(rows),
                'blocked_task_ids': [item['blocked_task_id'] for item in rows],
            },
            'role': next(iter(kinds)) if len(kinds) == 1 else 'mixed',
            'allocations': [
                {
                    'blocked_task_id': item['blocked_task_id'],
                    'share': _fraction(item['share']),
                    'kind': item['kind'],
                }
                for item in rows
            ],
        })

    next_ids = [
        task['id'] for task in state['tasks']
        if task['status'] not in ('accepted', 'blocked')
    ]
    next_ids.sort(key=lambda task_id: (
        rank_by_id.get(task_id, len(rank_by_id) + 1), task_id
    ))
    next_tasks = []
    for task_id in next_ids:
        task = tasks[task_id]
        row = {
            'id': task_id,
            'title': task['title'],
            'status': task['status'],
            'frontier_for_blocked_tasks': task_id in totals,
            'impact_units': _fraction(totals.get(task_id, Fraction(0, 1))),
        }
        if task_id in rank_by_id:
            row['impact_rank'] = rank_by_id[task_id]
        if task.get('stale_reason'):
            row['stale_reason'] = task['stale_reason']
        next_tasks.append(row)

    allocated = sum(totals.values(), Fraction(0, 1))
    report = {
        'project_id': state['project_id'],
        'snapshot': {
            'contract_revision': state['contract_revision'],
            'events_count': state['events_count'],
            'ledger_head': state['ledger_head'],
            'integrity': state['integrity'],
        },
        'blocked_task_count': len(blocked_rows),
        'allocated_impact_units': _fraction(allocated),
        'blocked_tasks': blocked_rows,
        'ranked_frontier': ranked_frontier,
        'next_tasks': next_tasks,
        'interpretation': {
            'unit': ('Each blocked task contributes exactly 1/1 impact unit, divided equally '
                     'among its distinct first nonblocked, unaccepted prerequisites.'),
            'meaning': ('Sole means a prerequisite receives the full point for a waiting task. '
                        'Shared means it splits the point with other open prerequisites. '
                        'Mixed means both occur.'),
            'limits': ('Impact is not an effort estimate and never implies automatic acceptance. '
                       'Refresh after changes to artifacts, the contract or owner decisions.'),
            'tie_breaker': 'Equal exact impact fractions are ordered by task id ascending.',
        },
    }
    if if_accepted:
        report['scenario'] = _acceptance_scenario(tasks, blocked, if_accepted)
    return report
