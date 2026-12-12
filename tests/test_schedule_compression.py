"""Deadline recovery with every remaining task retained."""
from copy import deepcopy
from itertools import product
import unittest

from rumbo.core import RumboError
from rumbo.schedule import forecast
from rumbo.timeline import render


def project(**parents):
    return dict(project_id='demo', contract_revision=3, tasks=[
        dict(id=k, title=k, dependencies=deps, status='blocked' if deps else 'unclaimed')
        for k, deps in parents.items()])


class CompressionTests(unittest.TestCase):
    def test_saving_one_shared_day_beats_shortening_both_branches(self):
        state = project(a=[], b=[], join=['a', 'b'])
        spec = dict(start='2027-01-11', deadline='2027-01-14',
                    workdays=dict(a=3, b=3, join=2),
                    minimum_workdays=dict(a=1, b=1, join=1))
        saved = deepcopy((spec, state))
        result = forecast(state, spec, deadline_options=True)
        response = result.pop('compression')
        self.assertEqual((spec, state), saved)
        self.assertEqual(response, dict(
            basis='dependencies', earliest_finish='2027-01-12', finish='2027-01-14',
            status='recoverable', minimum_reduction_workdays=1,
            changes=[dict(id='join', from_workdays=2, to_workdays=1)]))
        # The original deadline options still assume whole tasks are complete.
        self.assertEqual(result['deadline_options']['required_ids'], ['a', 'b'])
        del spec['minimum_workdays']
        self.assertEqual(result, forecast(state, spec, deadline_options=True))

    def test_unlisted_jobs_stay_fixed_and_a_late_release_is_respected(self):
        state = project(a=[], b=['a'])
        spec = dict(start='2027-01-09', days_off=['2027-01-13'], deadline='2027-01-17',
                    not_before={'b': '2027-01-14'}, workdays=dict(a=4, b=3),
                    minimum_workdays=dict(a=1))
        cut = forecast(state, spec)['compression']
        self.assertEqual((cut['status'], cut['earliest_finish'], cut['shortfall_workdays']),
                         ('out_of_reach', '2027-01-18', 1))
        self.assertIsNone(cut['minimum_reduction_workdays'])
        self.assertIsNone(cut['finish'])
        self.assertEqual(cut['changes'], [])
        spec['minimum_workdays']['b'] = 2
        cut = forecast(state, spec)['compression']
        self.assertEqual((cut['minimum_reduction_workdays'], cut['finish']), (3, '2027-01-15'))

    def test_slot_order_has_a_separate_optimum_and_own_preview(self):
        state = project(a=[], b=[], c=[])
        spec = dict(start='2027-01-11', deadline='2027-01-14', workdays=dict(a=3, b=3, c=3),
                    minimum_workdays=dict(a=1, b=1, c=1))
        result = forecast(state, spec, slots=2)
        self.assertEqual(result['compression']['status'], 'on_time')
        limited = result['capacity']['compression']
        self.assertEqual(limited['basis'], 'fixed_slot_order')
        self.assertEqual((limited['minimum_reduction_workdays'], limited['finish']), (2, '2027-01-14'))
        preview = forecast(state, spec, assumed_ids=['c'], slots=2)
        self.assertEqual(preview['capacity']['compression']['minimum_reduction_workdays'], 0)
        self.assertEqual(preview['capacity']['compression']['changes'], [])
        empty = forecast(state, spec, assumed_ids=['c', 'a', 'b'], slots=2)
        for section in (empty, empty['capacity']):
            self.assertEqual(section['compression']['status'], 'on_time')
            self.assertIsNone(section['compression']['earliest_finish'])
            self.assertIsNone(section['compression']['finish'])

    def test_crossing_paths_match_all_integer_reductions(self):
        # Compare two forks with a shared middle activity and distinct releases.
        state = project(a=[], b=[], c=['a'], d=['a', 'b'], e=['c', 'd'], f=['d'])
        spec = dict(start='2027-01-11', workdays=dict(a=3, b=4, c=2, d=3, e=3, f=3),
                    minimum_workdays=dict(a=1, b=2, c=1, d=1, e=1, f=1),
                    not_before={'c': '2027-01-15'})
        trials = {}
        ranges = [range(spec['minimum_workdays'][k], v + 1) for k, v in spec['workdays'].items()]
        for lengths in product(*ranges):
            a, b, c, d, e, f = lengths
            middle = max(a, b) + d
            last = max(max(a, 4) + c + e, middle + max(e, f))
            saved = sum(spec['workdays'].values()) - sum(lengths)
            trials[last] = min(trials.get(last, saved), saved)
        for n, end in enumerate([11, 12, 13, 14, 15, 18, 19, 20, 21, 22, 25], 1):
            spec['deadline'] = f'2027-01-{end}'
            expected = min((v for day, v in trials.items() if day <= n), default=None)
            cut = forecast(state, spec)['compression']
            self.assertEqual(cut['minimum_reduction_workdays'], expected)
            if expected is not None:
                changes = {r['id']: r['to_workdays'] for r in cut['changes']}
                replay = dict(spec, workdays={**spec['workdays'], **changes})
                self.assertEqual(forecast(state, replay)['finish'], cut['finish'])

    def test_deadline_and_minima_are_checked_even_on_removed_tasks(self):
        state = project(a=[])
        spec = dict(start='2027-01-11', workdays={'a': 4}, minimum_workdays={})
        with self.assertRaisesRegex(RumboError, 'deadline'):
            forecast(state, spec)
        with self.assertRaisesRegex(RumboError, 'deadline'):
            forecast(state, dict(spec, deadline='2027-01-10'))
        for floors in ([], {'a': True}, {'a': 0}, {'a': 5}, {'a': 2.5}, {'b': 1}):
            with self.subTest(floors=floors), self.assertRaisesRegex(RumboError, 'minimum_workdays'):
                forecast(state, dict(spec, deadline=spec['start'], minimum_workdays=floors),
                         assumed_ids=['a'])

    def test_long_horizon_does_not_require_one_step_per_day(self):
        state = project(a=[])
        spec = dict(start='0001-01-01', workdays={'a': 2_000_000}, deadline='0001-01-02',
                    minimum_workdays={'a': 1})
        cut = forecast(state, spec)['compression']
        self.assertEqual(cut['minimum_reduction_workdays'], 1_999_998)

    def test_timeline_keeps_the_two_questions_separate(self):
        state = project(a=[], b=[])
        for row in state['tasks']:
            row['title'] = 'Review <map>'
        spec = dict(start='2027-01-11', deadline='2027-01-13', workdays=dict(a=2, b=2),
                    minimum_workdays=dict(a=1))
        report = forecast(state, spec, slots=1, deadline_options=True)
        html = render(state, spec, dict(schedule=report))
        self.assertIn('Deadline options', html)
        self.assertIn('Keep every remaining task', html)
        self.assertIn('Slot assignments and task order stay fixed', html)
        self.assertIn('2 → 1 workday', html)
        self.assertIn('Review &lt;map&gt;</bdi> · <code>a</code>', html)
        self.assertNotIn('<map>', html)
