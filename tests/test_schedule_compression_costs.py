"""Per task costs for saved workdays and the price of one workday more or less."""
from copy import deepcopy
import unittest

from rumbo.core import RumboError
from rumbo.schedule import forecast


def project(**parents):
    return dict(project_id='demo', contract_revision=3, tasks=[
        dict(id=k, title=k, dependencies=deps, status='blocked' if deps else 'unclaimed')
        for k, deps in parents.items()])


SPEC = dict(start='2027-01-11', deadline='2027-01-14', workdays=dict(a=3, b=3, join=2),
            minimum_workdays=dict(a=1, b=1, join=1))


class CompressionCostTests(unittest.TestCase):
    def test_a_costly_shared_day_loses_to_two_cheap_branch_days(self):
        state = project(a=[], b=[], join=['a', 'b'])
        spec = dict(SPEC, cost_per_workday=dict(a=1, b=1, join=5))
        cut = forecast(state, spec)['compression']
        # The task-day answer is unchanged: one day from the join.
        self.assertEqual((cut['minimum_reduction_workdays'], cut['changes']),
                         (1, [dict(id='join', from_workdays=2, to_workdays=1)]))
        cheapest = cut['cheapest']
        self.assertEqual(cheapest['minimum_cost'], 2)
        self.assertEqual(cheapest['reduction_workdays'], 2)
        self.assertEqual(cheapest['finish'], '2027-01-14')
        self.assertEqual(cheapest['changes'], [
            dict(id='a', from_workdays=3, to_workdays=2, cost_per_workday=1, cost=1),
            dict(id='b', from_workdays=3, to_workdays=2, cost_per_workday=1, cost=1)])
        # One day sooner: a and b lose a second day each (2 more), cheaper than the join's 5.
        # One day later needs no cut, saving the 2.
        self.assertEqual((cheapest['cost_one_day_earlier'], cheapest['cost_one_day_later']), (2, 2))
        self.assertEqual(cut['marginal_workdays'], dict(one_day_earlier=2, one_day_later=1))

    def test_without_costs_the_output_is_unchanged(self):
        state = project(a=[], b=[], join=['a', 'b'])
        plain = forecast(state, deepcopy(SPEC), slots=2)
        spec = dict(SPEC, cost_per_workday=dict(a=1, b=1, join=1))
        costed = forecast(state, spec, slots=2)
        for block in (costed['compression'], costed['capacity']['compression']):
            self.assertEqual(block['cheapest']['minimum_cost'], block['minimum_reduction_workdays'])
            block.pop('cheapest')
            block.pop('marginal_workdays')
        self.assertEqual(costed, plain)
        self.assertNotIn('cheapest', plain['compression'])

    def test_on_time_and_out_of_reach(self):
        state = project(a=[], b=[], join=['a', 'b'])
        spec = dict(SPEC, deadline='2027-01-20', cost_per_workday=dict(a=2, b=2, join=3))
        cut = forecast(state, spec)['compression']
        self.assertEqual((cut['status'], cut['cheapest']['minimum_cost'], cut['cheapest']['changes']),
                         ('on_time', 0, []))
        self.assertEqual(cut['cheapest']['cost_one_day_later'], 0)
        spec['deadline'] = '2027-01-11'
        cut = forecast(state, spec)['compression']
        self.assertEqual(cut['status'], 'out_of_reach')
        self.assertIsNone(cut['cheapest']['minimum_cost'])
        self.assertEqual(cut['marginal_workdays'], dict(one_day_earlier=None, one_day_later=None))

    def test_large_costs_stay_fast(self):
        state = project(a=[], b=[], join=['a', 'b'])
        spec = dict(SPEC, cost_per_workday=dict(a=999999, b=1000000, join=1))
        self.assertEqual(forecast(state, spec)['compression']['cheapest']['minimum_cost'], 1)

    def test_inputs_are_checked(self):
        state = project(a=[], b=[], join=['a', 'b'])
        bad = [
            dict(SPEC, cost_per_workday=dict(a=1, b=1)),  # join missing
            dict(SPEC, cost_per_workday=dict(a=1, b=1, join=0)),
            dict(SPEC, cost_per_workday=dict(a=1, b=1, join=1.5)),
            dict(SPEC, cost_per_workday=dict(a=1, b=1, join=True)),
            dict(SPEC, cost_per_workday=dict(a=1, b=1, join=1, other=1)),
            dict({k: v for k, v in SPEC.items() if k != 'minimum_workdays'}, cost_per_workday=dict(a=1)),
            dict(SPEC, minimum_workdays=dict(a=1), cost_per_workday=dict(a=1, b=1)),
        ]
        for spec in bad:
            with self.subTest(spec=spec), self.assertRaises(RumboError):
                forecast(state, spec)


if __name__ == '__main__':
    unittest.main()
