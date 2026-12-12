"""The offline timeline reports verified schedule data without raw project records."""
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from rumbo.demo import create_demo
from rumbo.schedule import forecast
from rumbo.timeline import render


class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags, self.text = [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


def report(tasks, spec, assumed=(), options=False):
    state = dict(project_id='demo', contract_revision=3, tasks=tasks,
                 original_request='private request')
    result = dict(schedule=forecast(state, spec, deadline_options=options))
    if assumed:
        result['scenario'] = dict(assumed_ids=assumed, schedule=forecast(
            state, spec, assumed_ids=assumed, deadline_options=options))
    return render(state, spec, result)


def task(key, title, *deps):
    return dict(id=key, title=title, dependencies=list(deps), status='blocked' if deps else 'open')


class TimelineTests(unittest.TestCase):
    def test_literal_titles_and_no_requests_or_hidden_evidence(self):
        title = 'Été & "paper" <img src=x> </style><script>go()</script>'
        rows = [task('a', title), task('b', title),
                dict(task('c', 'private closed title'), status='accepted')]
        rows[0]['evidence'] = ['private evidence']
        html = report(rows, dict(start='2027-01-09', workdays={'a': 2, 'b': 1}))
        parsed = Markup(html)
        self.assertEqual(parsed.text.count(title), 2)
        self.assertNotIn('private', html)
        self.assertIn("default-src 'none'", html)
        self.assertFalse(any(k in ('img', 'script', 'link', 'input') or 'src' in a or 'href' in a
                             for k, a in parsed.tags))
        self.assertEqual([a['datetime'] for k, a in parsed.tags if k == 'time'],
                         ['2027-01-11', '2027-01-12'])
        for key in 'ab':
            self.assertIn(f'</bdi> · <code>{key}</code>', html)

    def test_scale_covers_initial_wait_and_is_shared_by_both_plans(self):
        spec = dict(start='2027-01-11', days_off=['2027-01-08', '2027-01-13', '2027-01-20'],
                    not_before={'b': '2027-01-14'}, workdays={'a': 4, 'b': 2},
                    deadline='2027-01-18')
        html = report([task('a', 'First'), task('b', 'Last', 'a')], spec, ['a'], True)
        views = html.split('<section')[1:]
        self.assertEqual(len(views), 2)
        for view in views:
            self.assertIn('--deadline:83.3333333%', view)
            self.assertEqual(view.count('<time '), 6)
            self.assertIn('Deadline options', view)
        self.assertIn('1 workday late', views[0])
        self.assertIn('1 workday early', views[1])
        self.assertIn('2 workdays earlier', html)
        self.assertIn('--start:33.3333333%', views[1])
        self.assertIn('Jan 13, 2027 excluded', html)

    def test_no_work_and_irreducible_delay(self):
        spec = dict(start='2027-01-11', workdays={'a': 1}, deadline='2027-01-11')
        html = report([task('a', 'First')], spec, ['a'], True)
        self.assertIn('No tasks remain', html)
        self.assertEqual(html.count('<time '), 1)
        self.assertIn('No work left', html)
        spec['workdays']['b'] = 4
        html = report([task('a', 'First'), task('b', 'Last', 'a')], spec, options=True)
        self.assertIn('3 workdays late', html)
        self.assertIn('<code>b</code> would still', html)

    def test_size_bounded_for_long_horizons(self):
        html = report([task('a', 'Task')], dict(start='0001-01-01', workdays={'a': 1},
                      not_before={'a': '9999-12-31'}))
        self.assertEqual(html.count('<time '), 6)
        self.assertLess(len(html), 20000)
        self.assertIn('Dec 31, 9999', html)
        self.assertNotIn('--width:0.0000000%', html)

    def test_cli_outputs_only_html_on_success_and_leaves_files_alone(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            create_demo(root)
            estimates = root / 'schedule.json'
            estimates.write_text(json.dumps(dict(start='2027-01-11', workdays=dict(
                accessibility=1, dependencies=2, docs=1, review=4, release=2))), encoding='utf-8')

            def files():
                return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}

            before = files()
            for args in [[], ['--schedule-template'], ['--schedule', str(estimates)]]:
                p = subprocess.run([sys.executable, '-m', 'rumbo', '--root', tmp, 'impact',
                                    '--timeline', *args], capture_output=True, timeout=10)
                self.assertEqual(files(), before)
                if '--schedule' in args:
                    self.assertEqual((p.returncode, p.stderr), (0, b''))
                    self.assertTrue(p.stdout.startswith(b'<!doctype html>'))
                    self.assertIn('Review export semantics', p.stdout.decode('utf-8'))
                else:
                    self.assertEqual((p.returncode, p.stdout), (2, b''))
                    self.assertIn(b'--schedule', p.stderr)
