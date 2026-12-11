"""Read-only forecasts, calendar boundaries and independent slack checks."""
from copy import deepcopy
from datetime import date, timedelta
from random import Random
import unittest

from rumbo.core import RumboError
from rumbo.schedule import forecast


def task(key, *dependencies, status=None):
    return dict(id=key, dependencies=list(dependencies),
                status=status or ('blocked' if dependencies else 'unclaimed'))


class ScheduleTests(unittest.TestCase):
    def test_diamond_ties_and_tightest_successor(self):
        tasks = [task('done', status='accepted'), task('seed', 'done', status='stale'),
                 task('left', 'seed'), task('right', 'seed'), task('small', 'seed'),
                 task('join', 'right', 'left'), task('other')]
        spec = {'start': '2024-02-28', 'workdays': {
            'seed': 1, 'left': 2, 'right': 2, 'join': 1, 'small': 1, 'other': 3}}
        result = forecast({'tasks': tasks[::-1]}, spec)
        self.assertEqual(result, forecast({'tasks': tasks}, spec))
        self.assertEqual(result['critical_ids'], ['join', 'left', 'right', 'seed'])
        self.assertEqual((result['workdays'], result['finish']), (4, '2024-03-04'))
        self.assertNotIn('deadline_margin_workdays', result)
        self.assertEqual([(t['id'], t['start'], t['finish'], t['slack_workdays'])
                          for t in result['tasks']], [
            ('join', '2024-03-04', '2024-03-04', 0),
            ('left', '2024-02-29', '2024-03-01', 0),
            ('other', '2024-02-28', '2024-03-01', 1),
            ('right', '2024-02-29', '2024-03-01', 0),
            ('seed', '2024-02-28', '2024-02-28', 0),
            ('small', '2024-02-29', '2024-02-29', 2),
        ])

    def test_weekend_start_holidays_and_a_release_gap_across_years(self):
        state = {'tasks': [task('a'), task('b', 'a'), task('c', 'b')]}
        spec = {'start': '2025-12-27', 'workdays': {'a': 1, 'b': 2, 'c': 1},
                'days_off': ['2025-12-29', '2025-12-28', '2026-01-01', '2025-12-29'],
                'not_before': {'a': '2025-10-01', 'b': '2026-01-01'},
                'deadline': '2026-01-04'}
        result = forecast(state, spec)
        self.assertEqual(result, {
            'start': '2025-12-27', 'finish': '2026-01-06', 'workdays': 5,
            'deadline': '2026-01-04', 'deadline_margin_workdays': -2,
            'critical_ids': ['b', 'c'],
            'tasks': [
                dict(id='a', start='2025-12-30', finish='2025-12-30', workdays=1, slack_workdays=1),
                dict(id='b', start='2026-01-02', finish='2026-01-05', workdays=2, slack_workdays=0),
                dict(id='c', start='2026-01-06', finish='2026-01-06', workdays=1, slack_workdays=0),
            ],
        })

    def test_inclusive_deadline_is_separate_from_slack(self):
        state = {'tasks': [task('a')]}
        spec = {'start': '2025-12-31', 'workdays': {'a': 2},
                'not_before': {'a': '2026-01-01'}, 'days_off': ['2026-01-05']}
        for deadline, margin in [('2025-12-30', -3), ('2026-01-02', 0),
                                 ('2026-01-04', 0), ('2026-01-05', 0),
                                 ('2026-01-06', 1)]:
            result = forecast(state, dict(spec, deadline=deadline))
            self.assertEqual((result['finish'], result['workdays']), ('2026-01-02', 3))
            self.assertEqual(result['deadline_margin_workdays'], margin)
            self.assertEqual(result['tasks'][0]['slack_workdays'], 0)

    def test_assumptions_change_only_the_remaining_forecast(self):
        state = {'tasks': [task('a'), task('b'), task('c', 'a', 'b')]}
        spec = {'start': '2024-01-01', 'workdays': {'a': 2, 'b': 4, 'c': 2}}
        original = deepcopy((state, spec))
        base = forecast(state, spec)
        short = forecast(state, spec, assumed_ids=['a'])
        long = forecast(state, spec, assumed_ids=['b', 'b'])
        both = forecast(state, spec, assumed_ids=('b', 'a'))
        self.assertEqual((state, spec), original)
        self.assertEqual([r['workdays'] for r in (base, short, long, both)], [6, 6, 4, 2])
        self.assertEqual([r['critical_ids'] for r in (base, short, long, both)],
                         [['b', 'c'], ['b', 'c'], ['a', 'c'], ['c']])
        self.assertEqual([t['id'] for t in long['tasks']], ['a', 'c'])

    def test_no_remaining_work_has_no_finish_or_deadline_margin(self):
        spec = {'start': '9999-12-31', 'deadline': '0001-01-01', 'workdays': {}}
        expected = dict(start=spec['start'], deadline=spec['deadline'], workdays=0,
                        finish=None, deadline_margin_workdays=None, critical_ids=[], tasks=[])
        self.assertEqual(forecast({'tasks': [task('a', status='accepted')]}, spec), expected)
        self.assertEqual(forecast({'tasks': [task('a')]},
                                  dict(spec, workdays={'a': 1}), assumed_ids=['a']), expected)

    def test_full_supported_calendar_and_overflow(self):
        state = {'tasks': [task('a')]}
        spec = dict(start='0001-01-01', workdays={'a': 2608615})
        self.assertEqual(forecast(state, spec)['finish'], '9999-12-31')
        with self.assertRaisesRegex(RumboError, 'after 9999-12-31'):
            forecast(state, dict(spec, start='0001-01-02'))
        with self.assertRaisesRegex(RumboError, 'after 9999-12-31'):
            forecast(state, dict(spec, start='9999-12-31',
                                 days_off=['9999-12-31'], workdays={'a': 1}))

    def test_bad_dates_shapes_and_ids(self):
        state = {'tasks': [task('a'), task('ok', status='accepted')]}
        spec = dict(start='2026-02-02', workdays={'a': 1})
        invalid = [None, [], {}, {'workdays': {}}, {'start': spec['start']},
                   dict(spec, extra=True), dict(spec, days_off=['2026-01-01'] * 10001)]
        for day in ['2026-02-29', '20261201', '2026-W01-1', '2026-2-1', '0000-01-01',
                    '2026-11-25T13:00', '', None, 1, True, {}]:
            invalid.extend([dict(spec, start=day), dict(spec, deadline=day),
                            dict(spec, days_off=[day]), dict(spec, not_before={'a': day})])
        for field, item in [('workdays', 1), ('not_before', '2026-02-02')]:
            for value in [[], None, False, 'a', {1: item}]:
                invalid.append(dict(spec, **{field: value}))
            for key in ['ok', 'extra']:
                with self.assertRaisesRegex(RumboError, f'Remove {key} from {field}'):
                    forecast(state, dict(spec, **{field: {'a': item, key: item}}))
        for value in ['2026-01-01', {}, None, False]:
            invalid.append(dict(spec, days_off=value))
        for value in [True, False, 0, -1, 1.0, 1.5, '1', None, [], {}, 10**1000]:
            invalid.append(dict(spec, workdays={'a': value}))
        for case in invalid:
            with self.subTest(case=case), self.assertRaises(RumboError):
                forecast(state, case)

    def test_assumptions_cannot_mask_missing_or_bad_inputs(self):
        state = {'tasks': [task('a'), task('b', 'a')]}
        spec = dict(start='2026-02-02', workdays={'a': 1, 'b': 1})
        for invalid in [dict(workdays={'b': 1}), dict(workdays={'a': 0, 'b': 1}),
                        dict(not_before={'a': 'bad'})]:
            with self.assertRaisesRegex(RumboError, r'workdays.*a|not_before.a'):
                forecast(state, dict(spec, **invalid), assumed_ids=['a'])
        for invalid in [['b'], ['unknown'], 'a', None, [False]]:
            with self.assertRaises(RumboError):
                forecast(state, spec, assumed_ids=invalid)

    def test_dense_contract(self):
        keys = [f't{i:02d}' for i in range(100)]
        state = {'tasks': [task(key, *keys[:i]) for i, key in enumerate(keys)]}
        spec = dict(start='2026-01-01', workdays=dict.fromkeys(keys, 1))
        result = forecast(state, spec)
        self.assertEqual(result['critical_ids'], keys)
        self.assertEqual(result['workdays'], 100)

    def test_against_day_by_day_simulation_and_individual_delays(self):
        rng = Random(821)
        epoch = date(2024, 2, 24)
        days = [epoch + timedelta(days=i) for i in range(90)]
        for case in range(32):
            tasks = []
            durations, releases = {}, {}
            for key in 'abcdef':
                deps = [row['id'] for row in tasks if rng.random() < 0.4]
                tasks.append(task(key, *deps))
                durations[key] = rng.randint(1, 4)
                releases[key] = rng.choice(days[:12])
            off = set(rng.sample(days[:30], 5))
            working = [day for day in days if day.weekday() < 5 and day not in off]

            def simulate(estimates):
                remaining = estimates.copy()
                starts, ends = {}, {}
                for number, day in enumerate(working, 1):
                    active = [t['id'] for t in tasks if remaining[t['id']]
                              and day >= releases[t['id']]
                              and all(dep in ends for dep in t['dependencies'])]
                    for key in active:
                        starts.setdefault(key, day)
                        remaining[key] -= 1
                        if not remaining[key]:
                            ends[key] = day
                    if not any(remaining.values()):
                        return number, starts, ends
                self.fail('Simulation exceeded its test calendar')

            spec = dict(start=epoch.isoformat(), workdays=durations,
                        days_off=sorted(day.isoformat() for day in off),
                        not_before={key: day.isoformat() for key, day in releases.items()})
            report = forecast({'tasks': tasks}, spec)
            length, starts, ends = simulate(durations)
            self.assertEqual(report['workdays'], length)
            self.assertEqual(report['finish'], max(ends.values()).isoformat())
            for row in report['tasks']:
                key, slack = row['id'], row['slack_workdays']
                with self.subTest(case=case, key=key):
                    self.assertEqual(row['start'], starts[key].isoformat())
                    self.assertEqual(row['finish'], ends[key].isoformat())
                    self.assertGreaterEqual(slack, 0)
                    for extra in (0, 1):
                        delayed = durations.copy()
                        delayed[key] += slack + extra
                        self.assertEqual(simulate(delayed)[0], length + extra)
