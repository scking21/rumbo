"""Deadline recovery against explicit workdays and every legal extra subset."""
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rumbo.core import RumboError
from rumbo.demo import create_demo
from rumbo.schedule import forecast


def project(**parents):
    return {'tasks': [dict(id=key, dependencies=list(deps),
                           status='blocked' if deps else 'unclaimed')
                      for key, deps in parents.items()]}


def subsets(keys):
    for size in range(len(keys) + 1):
        for group in combinations(sorted(keys), size):
            yield frozenset(group)


def simulate(state, spec, skipped):
    # Monday start, Wednesday off. Freeze readiness before spending each day.
    remaining = {k: n for k, n in spec['workdays'].items() if k not in skipped}
    for day in ('01', '02', '04', '05', '08', '09', '10', '11', '12'):
        today = '2030-04-' + day
        ready = [t['id'] for t in state['tasks'] if t['id'] in remaining
                 and remaining.keys().isdisjoint(t['dependencies'])
                 and spec['not_before'].get(t['id'], today) <= today]
        for key in ready:
            remaining[key] -= 1
            if not remaining[key]:
                del remaining[key]
        if not remaining:
            return today
    raise AssertionError('Schedule exceeds the explicit test calendar')


class DeadlineOptionsTests(unittest.TestCase):
    def test_all_subsets_of_original_roots(self):
        state = project(train=[], design=[], audit=[], asset=[],
                        join=['design', 'audit'], publish=['join', 'asset'], check=['audit'])
        spec = dict(start='2030-04-01', days_off=['2030-04-03'],
                    not_before={'join': '2030-04-02', 'train': '2030-04-02'},
                    workdays=dict(design=3, audit=3, train=4, asset=1, join=2, publish=1, check=3))
        roots = {'train', 'design', 'audit', 'asset'}
        finishes = {s: simulate(state, spec, s) for s in subsets(roots)}
        for initial in subsets(roots):
            for day in ('01', '04', '05', '07', '08', '09', '10'):
                with self.subTest(initial=sorted(initial), day=day):
                    spec['deadline'] = '2030-04-' + day
                    valid = [s for s in subsets(roots - initial) if finishes[s | initial] <= spec['deadline']]
                    report = forecast(state, spec, assumed_ids=sorted(initial), deadline_options=True)
                    self.assertEqual(report['finish'], finishes[initial])
                    options = report['deadline_options']
                    self.assertEqual(options['earliest_finish'], min(finishes.values()))
                    if not valid:
                        self.assertEqual(options['status'], 'out_of_reach')
                        self.assertIsNone(options['required_ids'])
                        continue
                    smallest = min(valid, key=len)
                    self.assertTrue(all(smallest <= s for s in valid))
                    self.assertEqual(options['status'], 'recoverable' if smallest else 'on_time')
                    self.assertEqual(options['required_ids'], sorted(smallest))
                    self.assertEqual(options['finish_with_required'], finishes[initial | smallest])

    def test_release_bound_survives_removing_the_only_ready_task(self):
        state = project(opening=[], gate=['opening'], fast=['gate'], slow=['gate'],
                        ship=['fast', 'slow'])
        spec = dict(start='2030-04-01', deadline='2030-04-07', days_off=['2030-04-08'],
                    not_before={'gate': '2030-04-05'},
                    workdays=dict(opening=8, gate=1, fast=1, slow=2, ship=1))
        for assumed in ([], ['opening']):
            options = forecast(state, spec, assumed_ids=assumed, deadline_options=True)['deadline_options']
            self.assertEqual(options, dict(status='out_of_reach', required_ids=None,
                                           earliest_finish='2030-04-11', shortfall_workdays=3,
                                           limiting_path=['gate', 'slow', 'ship']))
        with self.assertRaises(RumboError):
            forecast(state, spec, assumed_ids=['opening', 'gate'], deadline_options=True)

    def test_no_work_and_deadline_before_the_first_workday(self):
        spec = dict(start='2030-04-06', deadline='2030-04-07', workdays={'a': 1, 'b': 2})
        state = project(b=[], a=[])
        before = deepcopy((state, spec))
        for assumed, required in (([], ['a', 'b']), (['a'], ['b']), (['b', 'a'], [])):
            options = forecast(state, spec, assumed_ids=assumed, deadline_options=True)['deadline_options']
            self.assertEqual(options, dict(status='recoverable' if required else 'on_time',
                                           required_ids=required, earliest_finish=None,
                                           finish_with_required=None))
        self.assertEqual((state, spec), before)
        done = {'tasks': [dict(id='done', dependencies=[], status='accepted')]}
        result = forecast(done, dict(spec, workdays={}), deadline_options=True)
        self.assertEqual(result['deadline_options'], dict(status='on_time', required_ids=[],
                                                         earliest_finish=None, finish_with_required=None))

    def test_only_the_opt_in_requires_a_deadline_on_or_after_start(self):
        state = project(ready=[])
        for fields in ({}, {'deadline': '2030-04-06'}):
            spec = dict(start='2030-04-07', workdays={'ready': 1}, **fields)
            self.assertNotIn('deadline_options', forecast(state, spec))
            with self.assertRaisesRegex(RumboError, 'BAD_INPUT'):
                forecast(state, spec, deadline_options=True)

    def test_cli_compares_both_forecasts_without_touching_project_files(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        create_demo(root)
        path = root / 'estimates.json'
        spec = dict(start='2030-04-01', deadline='2030-04-04',
                    workdays=dict(review=3, dependencies=3, docs=1, accessibility=1, release=2))
        path.write_text(json.dumps(spec), encoding='utf-8')

        def snapshot():
            return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}

        before = snapshot()

        def impact(*args, error=False):
            process = subprocess.run([sys.executable, '-m', 'rumbo', '--root', str(root), 'impact', *args],
                                     capture_output=True, text=True, timeout=10)
            self.assertEqual(snapshot(), before)
            if error:
                self.assertEqual((process.returncode, process.stdout), (2, ''))
                self.assertIn('BAD_INPUT', process.stderr)
                return
            self.assertEqual((process.returncode, process.stderr), (0, ''))
            return json.loads(process.stdout)

        args = ('--schedule', str(path), '--if-accepted', 'review')
        ordinary = impact(*args)
        report = impact(*args, '--deadline-options')
        for section, required in ((report, ['dependencies', 'review']), (report['scenario'], ['dependencies'])):
            options = section['schedule'].pop('deadline_options')
            self.assertEqual(options['required_ids'], required)
        self.assertEqual(report, ordinary)
        impact('--deadline-options', error=True)
