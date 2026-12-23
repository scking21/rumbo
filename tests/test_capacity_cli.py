"""A slot-limited estimate accompanies the unbounded comparison."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from rumbo.core import RumboError
from rumbo.demo import create_demo
from rumbo.schedule import forecast
from rumbo.timeline import render


def proof_search_off():
    """Plan as if every proof search ran out at once, to reach unresolved answers."""
    return mock.patch.multiple('rumbo.capacity', _STEPS=0, _ROUNDS=0, _ENERGY=0)


def example(lengths, **predecessors):
    days = {chr(65 + i): n for i, n in enumerate(lengths)}
    tasks = [dict(id=k, title=k, status='blocked' if k in predecessors else 'unclaimed',
                  dependencies=list(predecessors.get(k, ()))) for k in days]
    return dict(project_id='trial', contract_revision=1, tasks=tasks), dict(start='2027-01-11', workdays=days)


class CapacityForecastTests(unittest.TestCase):
    def test_dates_delays_release_and_deadline_on_a_holiday(self):
        state, spec = example([5, 5, 10])
        spec.update(not_before={'C': '2027-01-12'}, days_off=['2027-01-13'], deadline='2027-01-25')
        actual = forecast(state, spec, slots=2)
        plan = actual.pop('capacity')
        self.assertEqual(actual, forecast(state, spec))
        self.assertTrue(plan['optimal'])
        self.assertEqual(plan['workdays'], 11)
        self.assertEqual(plan['finish'], '2027-01-26')
        self.assertEqual(plan['lower_bound_finish'], plan['finish'])
        self.assertEqual(plan['deadline_status'], 'impossible')
        self.assertEqual(plan['deadline_margin_workdays'], -1)
        self.assertEqual(sorted(row['delay_workdays'] for row in plan['tasks']), [0, 0, 5])
        spec['deadline'] = '2027-01-27'
        spec['days_off'].append(spec['deadline'])
        result = forecast(state, spec, slots=2)['capacity']
        self.assertEqual((result['deadline_status'], result['deadline_margin_workdays']), ('met', 0))

    def test_two_slots_can_meet_the_deadline_without_an_extra_decision(self):
        state, spec = example([8, 4, 6, 7, 6, 3, 6, 3, 7])
        spec.update(deadline='2027-02-12')
        raw = forecast(state, spec, slots=2, deadline_options=True)
        plan = raw['capacity']
        self.assertEqual((plan['workdays'], plan['lower_bound_workdays']), (25, 25))
        self.assertEqual(plan['finish'], spec['deadline'])
        self.assertEqual(plan['deadline_status'], 'met')
        self.assertEqual(plan['deadline_options']['minimum_count'], 0)
        self.assertNotIn('A different assignment might meet', render(state, spec, {'schedule': raw}))

    def test_removed_dependency_exposes_an_independent_two_slot_plan(self):
        state, spec = example([1, 8, 4, 6, 7, 6, 3, 6, 3, 7], **dict.fromkeys('BCDEFGHIJ', 'A'))
        spec.update(deadline='2027-02-12')
        plan = forecast(state, spec, slots=2, deadline_options=True)['capacity']
        info = plan['deadline_options']
        self.assertEqual(info['minimum_count'], 1)
        self.assertEqual(info['choices'], [dict(assume_ids=['A'], workdays=25, finish='2027-02-12')])
        preview = forecast(state, spec, slots=2, assumed_ids=['A'])['capacity']
        self.assertTrue(preview['optimal'])
        self.assertEqual(preview['finish'], spec['deadline'])

    def test_smaller_group_can_leave_an_open_task_in_the_plan(self):
        state, spec = example([4, 4, 5, 1, 4, 4, 7, 7, 8, 3, 7],
                              C='B', E='D', F='D', G='AC', H='EF', I='C', K='AD')
        spec.update(deadline='2027-01-29')
        info = forecast(state, spec, slots=3, deadline_options=True)['capacity']['deadline_options']
        self.assertEqual(info['minimum_count'], 3)
        self.assertEqual(info['choices'], [dict(assume_ids=['A', 'B', 'D'], workdays=15, finish='2027-01-29')])
        self.assertIsNone(info['minimum_set_count'])

    def test_only_raise_the_count_bound_after_excluding_all_smaller_groups(self):
        state, spec = example([6, 9, 5, 4, 10, 8, 7, 4, 5, 10], J='ACH')
        spec.update(deadline='2027-01-27')
        info = forecast(state, spec, slots=2, deadline_options=True)['capacity']['deadline_options']
        self.assertEqual((info['count_lower_bound'], info['minimum_count']), (7, 7))
        state, spec = example([6, 8, 2, 2, 6, 8, 3, 6, 2, 2, 6], F='C', J='H', K='AC')
        spec.update(deadline='2027-01-25')
        info = forecast(state, spec, slots=2, deadline_options=True)['capacity']['deadline_options']
        self.assertEqual(info['count_lower_bound'], 5)
        self.assertEqual(len(info['choices'][0]['assume_ids']), 6)
        self.assertIsNone(info['minimum_count'])

    def test_unproved_gap_does_not_rule_out_a_possible_deadline(self):
        state, spec = example([8, 4, 6, 7, 6, 3, 6, 3, 7], F="A")
        # The two groups (8, 4, 6, 7) and (6, 3, 6, 3, 7) each take 25.
        spec.update(deadline='2027-02-12')
        # The exact search finds that plan and proves it.
        raw = forecast(state, spec, slots=2)
        plan = raw['capacity']
        self.assertEqual((plan['workdays'], plan['lower_bound_workdays']), (25, 25))
        self.assertTrue(plan['optimal'])
        self.assertEqual(plan['deadline_status'], 'met')
        self.assertNotIn('A different assignment might meet', render(state, spec, {'schedule': raw}))
        # When the search runs out first, the gap stays honest and unresolved.
        with proof_search_off():
            raw = forecast(state, spec, slots=2)
        plan = raw['capacity']
        self.assertEqual(plan['lower_bound_workdays'], 25)
        self.assertEqual(plan['lower_bound_finish'], spec['deadline'])
        self.assertEqual(plan['workdays'], 26)
        self.assertFalse(plan['optimal'])
        self.assertEqual(plan['deadline_status'], 'unresolved')
        html = render(state, spec, {'schedule': raw})
        self.assertIn('A different assignment might meet the deadline', html)
        self.assertIn('Feb 12, 2027', html)
        self.assertIn('Feb 15, 2027', html)
        self.assertIn('1 workday late', html)
        self.assertNotIn('out of reach', html)

    def test_count_all_minimal_sets_but_keep_the_report_bounded(self):
        state, spec = example([2] * 8)
        spec.update(deadline='2027-01-14')
        plan = forecast(state, spec, slots=2, deadline_options=True)
        options = plan['capacity']['deadline_options']
        self.assertEqual(plan['deadline_options']['status'], 'on_time')
        self.assertEqual((options['minimum_count'], options['minimum_set_count']), (4, 70))
        self.assertEqual(options['count_lower_bound'], 4)
        self.assertEqual(len(options['choices']), 5)
        self.assertEqual(options['choices'][0]['assume_ids'], list('ABCD'))
        for choice in options['choices']:
            replay = forecast(state, spec, slots=2, assumed_ids=choice['assume_ids'])['capacity']
            self.assertEqual(replay['finish'], choice['finish'])
            self.assertEqual(replay['deadline_status'], 'met')
        self.assertIn('Showing 5 of 70', render(state, spec, dict(schedule=plan)))

    def test_blocked_work_is_never_an_extra_choice(self):
        state, spec = example([1, 2, 2], B='A', C='A')
        spec.update(deadline='2027-01-12')
        for assumed in ([], ['A']):
            plan = forecast(state, spec, slots=1, deadline_options=True, assumed_ids=assumed)
            result = plan['capacity']['deadline_options']
            self.assertEqual(result, dict(status='out_of_reach', count_lower_bound=None,
                                          minimum_count=None, minimum_set_count=0, choices=[],
                                          remaining_lower_bound_workdays=4, shortfall_workdays_at_least=2))
            self.assertIn('at least 2 workdays late', render(state, spec, dict(schedule=plan)))

    def test_weekend_deadline_allows_no_work_and_empty_preview(self):
        state, spec = example([2, 9])
        spec.update(start='2027-01-09', deadline='2027-01-10')
        result = forecast(state, spec, slots=2, deadline_options=True)['capacity']['deadline_options']
        self.assertEqual(result['choices'], [dict(assume_ids=['A', 'B'], workdays=0, finish=None)])
        done = forecast(state, spec, slots=2, deadline_options=True, assumed_ids=['B', 'A'])
        self.assertEqual(done['capacity']['deadline_options']['minimum_count'], 0)
        self.assertEqual(done['capacity']['deadline_options']['status'], 'on_time')

    def test_a_large_uncertain_gap_is_not_proof_of_a_required_decision(self):
        lengths = [8, 4, 6, 7, 6, 3, 6, 3, 7]
        state, spec = example(lengths, F="A")
        spec.update(deadline='2027-02-12')
        info = forecast(state, spec, slots=2, deadline_options=True)['capacity']['deadline_options']
        # A proved 25 workday plan meets the deadline with no assumption.
        self.assertEqual((info['status'], info['minimum_count']), ('on_time', 0))
        with proof_search_off():
            info = forecast(state, spec, slots=2, deadline_options=True)['capacity']['deadline_options']
        self.assertEqual(info['count_lower_bound'], 0)
        self.assertIsNone(info['minimum_count'])
        self.assertIsNone(info['minimum_set_count'])
        self.assertEqual(info['status'], 'recoverable')
        self.assertEqual(len(info['choices'][0]['assume_ids']), 1)
        state, spec = example([1] + lengths, **{key: 'AB' if key == 'G' else 'A' for key in 'BCDEFGHIJ'})
        spec.update(deadline='2027-02-12')
        preview = forecast(state, spec, slots=2, deadline_options=True, assumed_ids=['A'])
        self.assertTrue(preview['capacity']['optimal'])
        self.assertEqual(preview['capacity']['deadline_options']['status'], 'on_time')
        with proof_search_off():
            preview = forecast(state, spec, slots=2, deadline_options=True, assumed_ids=['A'])
        info = preview['capacity']['deadline_options']
        self.assertEqual(info['status'], 'unresolved')
        self.assertFalse(info['choices'])
        self.assertIsNone(info['minimum_count'])

    def test_nested_releases_can_require_two_removals(self):
        # One slot, 12 days, 17 total workdays. No single omission can
        # remove five days overall and also make the final three days fit.
        state, spec = example([6, 2, 2, 2, 1, 1, 1, 1, 1])
        spec.update(deadline='2027-01-26', not_before={'B': '2027-01-22', 'C': '2027-01-22'})
        plan = forecast(state, spec, slots=1, deadline_options=True)
        info = plan['capacity']['deadline_options']
        self.assertEqual(info['minimum_count'], 2)
        self.assertEqual(info['count_lower_bound'], 2)
        self.assertIn(info['choices'][0]['assume_ids'], [['A', 'B'], ['A', 'C']])

    def test_deadline_options_need_a_deadline_in_both_models(self):
        state, spec = example([1])
        for slots in (1, None):
            with self.assertRaises(RumboError):
                forecast(state, spec, slots=slots, deadline_options=True)

    def test_preview_keeps_the_original_slot_order_when_it_compacts_better(self):
        # Refinement cuts the original finish from 23 to 22. After removing
        # C, the prior slot order fits 61 days of work into 21 on three slots.
        state, spec = example([1, 8, 3, 2, 8, 11, 5, 6, 11, 9], E='C')
        spec.update(not_before={'D': '2027-01-19'}, deadline='2027-02-08')
        current = forecast(state, spec, slots=3)['capacity']
        preview = forecast(state, spec, slots=3, assumed_ids=['C'])['capacity']
        self.assertEqual((current['workdays'], preview['workdays']), (22, 21))
        self.assertTrue(preview['optimal'])
        self.assertEqual(preview['deadline_status'], 'met')
        self.assertNotIn('C', [t['id'] for t in preview['tasks']])

    def test_preview_cannot_get_slower_by_removing_open_work(self):
        # A fresh greedy assignment can take 13 days after removing A. Reusing
        # the original order on each slot keeps a 12-day witness available.
        state, spec = example([1, 2, 4, 1, 9, 4, 7, 3, 8, 9], B='A', G='F', H='B', J='A')
        current = forecast(state, spec, slots=4)['capacity']
        preview = forecast(state, spec, slots=4, assumed_ids=['A'])['capacity']
        self.assertEqual((current['workdays'], preview['workdays']), (12, 12))
        self.assertTrue(preview['optimal'])
        self.assertNotIn('A', [t['id'] for t in preview['tasks']])
        self.assertNotIn('deadline_status', preview)

    def test_bad_capacity_overflow_and_no_remaining_work(self):
        state, spec = example([1, 1])
        spec.update(start='9999-12-31', deadline='9999-12-31')
        for invalid in (0, -1, 101, '2', True, 1.5):
            with self.assertRaises(RumboError):
                forecast(state, spec, slots=invalid)
        with self.assertRaisesRegex(RumboError, 'beyond 9999'):
            forecast(state, spec, slots=1)
        self.assertEqual(forecast(state, spec, slots=100)['capacity']['finish'], '9999-12-31')
        plan = forecast(state, spec, slots=1, assumed_ids=['A', 'B'])['capacity']
        self.assertEqual(plan, dict(slots=1, lower_bound_workdays=0, lower_bound_finish=None,
                                    workdays=0, finish=None, optimal=True, tasks=[],
                                    deadline_margin_workdays=None, deadline_status='met'))

    def test_read_only_cli_and_incompatible_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_demo(root)
            spec = root / 'days.json'
            spec.write_text(json.dumps(dict(start='2027-01-11', deadline='2027-01-18',
                            days_off=['2027-01-13'], not_before={'accessibility': '2027-01-14'},
                            workdays=dict(accessibility=1, dependencies=2, docs=1, review=4, release=2))))

            def files():
                return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}

            before = files()

            def read(*args, error=False):
                result = subprocess.run([sys.executable, '-m', 'rumbo', '--root', tmp, 'impact',
                                         '--slots', '1', *args], capture_output=True, text=True, timeout=10)
                self.assertEqual(files(), before)
                if error:
                    self.assertEqual((result.returncode, result.stdout), (2, ''))
                    self.assertIn('BAD_INPUT', result.stderr)
                    return
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                return result.stdout

            read(error=True)
            read('--schedule-template', error=True)
            args = ('--schedule', str(spec), '--if-accepted', 'review')
            combined = json.loads(read(*args, '--deadline-options'))
            baseline = combined['schedule']['capacity']['deadline_options']
            after = combined['scenario']['schedule']['capacity']['deadline_options']
            self.assertEqual((baseline['minimum_count'], baseline['minimum_set_count']), (2, 3))
            self.assertEqual((after['minimum_count'], after['minimum_set_count']), (1, 3))
            self.assertEqual(after['choices'][0]['assume_ids'], ['dependencies'])
            self.assertEqual(baseline['choices'][0]['finish'], '2027-01-15')
            self.assertEqual(read(*args, '--deadline-options', '--timeline').count('Deadline options'), 2)
            report = json.loads(read(*args))
            self.assertEqual(report['schedule']['capacity']['finish'], '2027-01-25')
            self.assertEqual(report['scenario']['schedule']['capacity']['finish'], '2027-01-19')
            html = read(*args, '--timeline')
            self.assertIn('Jan 25, 2027', html)
            self.assertIn('1 slot', html)
            self.assertIn('Delayed start', html)
            self.assertNotIn('of slack', html)
            self.assertNotIn('Independent tasks run in parallel', html)
