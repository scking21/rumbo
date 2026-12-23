"""Likely and safe finishes under shared delays: additive fields on the forecast."""
from copy import deepcopy
from math import log
from statistics import NormalDist
import unittest

from rumbo.core import RumboError
from rumbo.schedule import forecast


DEMO_STATE = {'project_id': 'synthetic-csv-demo', 'contract_revision': 1, 'tasks': [
    dict(id='export', status='accepted', dependencies=[]),
    dict(id='dependencies', status='ready', dependencies=[]),
    dict(id='review', status='ready', dependencies=['export']),
    dict(id='docs', status='ready', dependencies=['export']),
    dict(id='accessibility', status='ready', dependencies=[]),
    dict(id='release', status='blocked', dependencies=['dependencies', 'review'])]}
DEMO_SPEC = {'start': '2027-01-11',
             'workdays': {'accessibility': 1, 'dependencies': 2, 'docs': 1, 'release': 2, 'review': 4},
             'days_off': ['2027-01-13'], 'not_before': {'accessibility': '2027-01-14'},
             'deadline': '2027-01-18'}


def project(**parents):
    return dict(project_id='demo', contract_revision=1, tasks=[
        dict(id=k, title=k, dependencies=deps, status='blocked' if deps else 'unclaimed')
        for k, deps in parents.items()])


class UncertaintyTests(unittest.TestCase):
    def test_demo_reports_likely_and_safe_dates_and_deadline_chance(self):
        result = forecast(DEMO_STATE, dict(DEMO_SPEC, uncertainty={}))
        u = result['uncertainty']
        self.assertEqual(result['finish'], '2027-01-19')
        self.assertEqual((u['spread'], u['shared'], u['status']), (0.5, 0.3, 'computed'))
        self.assertEqual((u['likely_finish'], u['safe_finish']), ('2027-01-19', '2027-01-21'))
        self.assertEqual((u['likely_workdays'], u['safe_workdays']), (6, 8))
        self.assertEqual(u['plan_chance'], 0.548)
        self.assertEqual(u['deadline_chance'], 0.358)
        # No merge joins paths with a common ancestor, so the products are exact.
        self.assertEqual(u['method'], 'exact')

    def test_fields_are_additive(self):
        spec = deepcopy(DEMO_SPEC)
        plain = forecast(DEMO_STATE, spec, deadline_options=True, slots=2)
        spec['uncertainty'] = {'spread': 0.4}
        saved = deepcopy(spec)
        extended = forecast(DEMO_STATE, spec, deadline_options=True, slots=2)
        self.assertEqual(spec, saved)
        extended.pop('uncertainty')
        self.assertEqual(extended, plain)
        self.assertNotIn('uncertainty', plain)

    def test_no_spread_returns_the_plan_with_certainty(self):
        for spread in (0, 0.02):
            u = forecast(DEMO_STATE, dict(DEMO_SPEC, uncertainty={'spread': spread}))['uncertainty']
            self.assertEqual((u['likely_finish'], u['safe_finish']), ('2027-01-19',) * 2)
            self.assertEqual((u['plan_chance'], u['deadline_chance']), (1.0, 0.0))

    def test_independent_tasks_match_the_exact_product(self):
        state = project(a=[], b=[])
        spec = dict(start='2027-01-04', workweek=7, workdays=dict(a=3, b=5),
                    deadline='2027-01-09', uncertainty={'spread': 0.5, 'shared': 0})
        u = forecast(state, spec)['uncertainty']
        normal = NormalDist()

        def within(n, days):
            return normal.cdf((log(days) - log(n - 0.5)) / 0.5)

        # Plan finish is offset 4 (five workdays); the deadline is offset 5.
        self.assertAlmostEqual(u['plan_chance'], round(within(3, 5) * within(5, 5), 3))
        self.assertAlmostEqual(u['deadline_chance'], round(within(3, 6) * within(5, 6), 3))

    def test_shared_delays_widen_the_safe_date_on_a_chain(self):
        state = project(a=[], b=['a'], c=['b'], d=['c'])
        spec = dict(start='2027-01-04', workweek=7, workdays=dict(a=5, b=5, c=5, d=5))
        safe = [forecast(state, dict(spec, uncertainty={'shared': rho}))['uncertainty']['safe_workdays']
                for rho in (0, 0.3, 0.6)]
        self.assertEqual(safe, sorted(safe))
        self.assertLess(safe[0], safe[2])
        self.assertEqual(forecast(state, dict(spec, uncertainty={}))['uncertainty']['method'], 'exact')

    def test_shared_paths_use_the_lattice_and_match_exact_enumeration(self):
        # a feeds both b and c, which meet again at d: the product rule would be too late.
        state = project(a=[], b=['a'], c=['a'], d=['b', 'c'])
        workdays = dict(a=3, b=4, c=4, d=2)
        spec = dict(start='2027-01-04', workweek=7, workdays=workdays,
                    uncertainty={'spread': 0.4, 'shared': 0})
        result = forecast(state, spec)
        u = result['uncertainty']
        self.assertEqual(u['method'], 'lattice')
        normal = NormalDist()

        def mass(n):
            out, before = {}, 0.0
            for k in range(1, 40):
                below = normal.cdf((log(k) - log(n - 0.5)) / 0.4)
                out[k] = below - before
                before = below
            return out

        masses = {k: mass(n) for k, n in workdays.items()}
        exact = {}
        for da, pa in masses['a'].items():
            for db, pb in masses['b'].items():
                for dc, pc in masses['c'].items():
                    w = pa * pb * pc
                    if w < 1e-12:
                        continue
                    for dd, pd in masses['d'].items():
                        end = da + max(db, dc) + dd
                        exact[end] = exact.get(end, 0.0) + w * pd
        plan = result['workdays']
        within_plan = sum(p for end, p in exact.items() if end <= plan)
        self.assertAlmostEqual(u['plan_chance'], within_plan, delta=0.02)
        total, safe = 0.0, None
        for end in sorted(exact):
            total += exact[end]
            if total >= 0.8:
                safe = end
                break
        self.assertLessEqual(abs(u['safe_workdays'] - safe), 1)

    def test_a_day_off_never_moves_dates_earlier_and_output_repeats(self):
        base = forecast(DEMO_STATE, dict(DEMO_SPEC, uncertainty={}))['uncertainty']
        again = forecast(DEMO_STATE, dict(DEMO_SPEC, uncertainty={}))['uncertainty']
        self.assertEqual(base, again)
        later = forecast(DEMO_STATE, dict(DEMO_SPEC, days_off=['2027-01-13', '2027-01-20'],
                                          uncertainty={}))['uncertainty']
        self.assertGreaterEqual(later['safe_finish'], base['safe_finish'])
        self.assertGreaterEqual(later['likely_finish'], base['likely_finish'])

    def test_preview_and_empty_plan(self):
        spec = dict(DEMO_SPEC, uncertainty={})
        preview = forecast(DEMO_STATE, spec, assumed_ids=['review'])
        self.assertLess(preview['uncertainty']['safe_finish'], '2027-01-21')
        state = deepcopy(DEMO_STATE)
        for task in state['tasks']:
            task['status'] = 'accepted'
        empty = forecast(state, dict(start='2027-01-11', workdays={}, deadline='2027-01-18',
                                     uncertainty={}))['uncertainty']
        self.assertEqual((empty['likely_finish'], empty['deadline_chance']), (None, 1.0))

    def test_inputs_are_checked(self):
        for bad in ({'spread': -0.1}, {'spread': 3}, {'shared': 1.5}, {'shared': True},
                    {'spread': '0.5'}, {'tail': 1}, []):
            with self.subTest(bad=bad), self.assertRaises(RumboError):
                forecast(DEMO_STATE, dict(DEMO_SPEC, uncertainty=bad))

    def test_very_long_estimates_are_declined_not_slow(self):
        state = project(a=[], b=['a'])
        spec = dict(start='2027-01-04', workdays=dict(a=2000, b=2000), uncertainty={'spread': 1})
        u = forecast(state, spec)['uncertainty']
        self.assertEqual(u['status'], 'not_computed')
        self.assertNotIn('safe_finish', u)


if __name__ == '__main__':
    unittest.main()
