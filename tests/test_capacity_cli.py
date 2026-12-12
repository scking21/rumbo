"""A slot-limited estimate accompanies the unbounded comparison."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rumbo.core import RumboError
from rumbo.demo import create_demo
from rumbo.schedule import forecast
from rumbo.timeline import render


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

    def test_unproved_gap_does_not_rule_out_a_possible_deadline(self):
        state, spec = example([8, 4, 6, 7, 6, 3, 6, 3, 7])
        # The two groups (8, 4, 6, 7) and (6, 3, 6, 3, 7) each take 25.
        spec.update(deadline='2027-02-12')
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
            read('--schedule', str(spec), '--deadline-options', error=True)
            args = ('--schedule', str(spec), '--if-accepted', 'review')
            report = json.loads(read(*args))
            self.assertEqual(report['schedule']['capacity']['finish'], '2027-01-25')
            self.assertEqual(report['scenario']['schedule']['capacity']['finish'], '2027-01-19')
            html = read(*args, '--timeline')
            self.assertIn('Jan 25, 2027', html)
            self.assertIn('1 slot', html)
            self.assertIn('Delayed start', html)
            self.assertNotIn('of slack', html)
            self.assertNotIn('Independent tasks run in parallel', html)
