"""Operator forecasts use a single read-only project snapshot."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rumbo.demo import create_demo


class ScheduleCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        create_demo(self.root)
        self.database = self.root / '.rumbo' / 'state.sqlite3'
        self.spec = self.root / 'working days.json'
        self.data = dict(start='2027-01-09', days_off=['2027-01-13'],
                         workdays=dict(dependencies=2, review=4, release=2, docs=1, accessibility=1),
                         deadline='2027-01-18')
        self.spec.write_text(json.dumps(self.data), encoding='utf-8')
        self.before = self.ledger()

    def ledger(self):
        return self.database.read_bytes(), self.database.stat().st_mtime_ns

    def preview(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, '-m', 'rumbo', '--root', str(self.root), 'impact', *map(str, args)],
            text=True, capture_output=True, timeout=10)
        self.assertEqual(self.ledger(), self.before)
        if error:
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, '')
            self.assertNotIn('Traceback', result.stderr)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual((result.returncode, result.stderr), (0, ''))
            return json.loads(result.stdout)

    def test_dates_change_independently_of_structural_rounds(self):
        initial = self.preview()
        scheduled = self.preview('--schedule', self.spec)
        actual = scheduled.pop('schedule')
        self.assertEqual(scheduled, initial)
        self.assertEqual((actual['finish'], actual['deadline_margin_workdays']), ('2027-01-19', -1))
        self.assertEqual(actual['critical_ids'], ['release', 'review'])
        before = self.spec.read_bytes()
        report = self.preview('--schedule', self.spec, '--if-accepted', 'review')
        scenario = report.pop('scenario')
        self.assertEqual(report.pop('schedule'), actual)
        self.assertEqual(report, initial)
        self.assertEqual((scenario['rounds_before'], scenario['rounds_after']), (2, 2))
        after = scenario['schedule']
        self.assertEqual((after['finish'], after['deadline_margin_workdays']), ('2027-01-15', 1))
        self.assertEqual(after['critical_ids'], ['dependencies', 'release'])
        self.assertEqual(self.spec.read_bytes(), before)

    def test_minimum_durations_compare_savings_without_changing_estimates(self):
        self.data['minimum_workdays'] = dict(review=2)
        self.spec.write_text(json.dumps(self.data), encoding='utf-8')
        before = self.spec.read_bytes()
        impact = self.preview('--schedule', self.spec, '--slots', 1, '--if-accepted', 'review')
        self.assertEqual(self.spec.read_bytes(), before)
        current = impact['schedule']
        self.assertEqual(current['compression']['minimum_reduction_workdays'], 1)
        self.assertEqual(current['capacity']['compression']['shortfall_workdays'], 3)
        self.assertEqual(impact['scenario']['schedule']['compression']['status'], 'on_time')
        self.data['minimum_workdays']['review'] = 5
        self.spec.write_text(json.dumps(self.data), encoding='utf-8')
        self.preview('--schedule', self.spec, error='minimum_workdays.review')

    def test_reject_estimates_that_do_not_match_the_current_project(self):
        del self.data['workdays']['review']
        self.spec.write_text(json.dumps(self.data), encoding='utf-8')
        self.preview('--schedule', self.spec, '--if-accepted', 'review', error='review')
        self.data['workdays']['export'] = 1
        self.spec.write_text(json.dumps(self.data), encoding='utf-8')
        self.preview('--schedule', self.spec, error='export')

    def test_template_has_only_real_open_tasks_and_detects_stale_inputs(self):
        sheet = self.preview('--schedule-template')
        self.assertEqual(sheet, {'contract': {'project_id': 'synthetic-csv-demo', 'revision': 1},
                                 'start': None, 'workdays': dict.fromkeys(self.data['workdays'])})
        self.preview('--schedule-template', '--if-accepted', 'review', error='--if-accepted')
        self.preview('--schedule-template', '--schedule', self.spec, error='--schedule')
        sheet.update(self.data)
        self.spec.write_text(json.dumps(sheet), encoding='utf-8')
        self.assertEqual(self.preview('--schedule', self.spec)['schedule']['finish'], '2027-01-19')
        for change, error in [({'revision': 2}, 'Refresh --schedule-template'),
                              ({'project_id': 'other'}, 'Refresh --schedule-template'),
                              ({'revision': True}, 'contract.revision')]:
            stale = dict(sheet, contract={**sheet['contract'], **change})
            self.spec.write_text(json.dumps(stale), encoding='utf-8')
            self.preview('--schedule', self.spec, error=error)

    def test_input_bounds_and_duplicate_keys(self):
        self.preview('--schedule', self.root, error='regular file')
        self.preview('--schedule', self.root / 'absent', error='regular file')
        for raw, reason in [
            (b'{"workdays":{"review":1,"review":2}}', 'Duplicate object key'),
            (b'\xff', 'utf-8'), (b'[' * 1000, 'nesting'),
            (self.spec.read_bytes().ljust(131073), '128 KiB'),
        ]:
            with self.subTest(reason=reason):
                self.spec.write_bytes(raw)
                self.preview('--schedule', self.spec, error=reason)
        self.spec.write_text(json.dumps(self.data).ljust(131072), encoding='utf-8')
        self.assertEqual(self.preview('--schedule', self.spec)['schedule']['workdays'], 6)
