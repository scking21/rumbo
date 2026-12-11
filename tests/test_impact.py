"""Exact, read-only dependency impact explanations."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from rumbo.core import Engine
from rumbo.impact import analyze_impact


def task(task_id, dependencies, status, title=None):
    return dict(id=task_id, title=title or task_id.upper(), dependencies=dependencies,
                status=status)


def state(tasks):
    return dict(project_id='impact-fixture', contract_revision=4, events_count=9,
                ledger_head='a' * 64, integrity={'valid': True}, tasks=tasks)


class ImpactMathTests(unittest.TestCase):
    def test_diamond_deduplicates_frontier_and_reports_direct_missing_dependencies(self):
        report = analyze_impact(state([
            task('source', [], 'unclaimed', 'Source proof'),
            task('left', ['source'], 'blocked', 'Left branch'),
            task('right', ['source'], 'blocked', 'Right branch'),
            task('release', ['left', 'right'], 'blocked', 'Release'),
        ]))
        self.assertEqual(report['allocated_impact_units'], '3/1')
        self.assertEqual(report['ranked_frontier'], [{
            'rank': 1, 'id': 'source', 'title': 'Source proof', 'status': 'unclaimed',
            'impact_units': '3/1',
            'downstream_reach': {
                'count': 3, 'blocked_task_ids': ['left', 'release', 'right'],
            },
            'role': 'sole',
            'allocations': [
                {'blocked_task_id': 'left', 'share': '1/1', 'kind': 'sole'},
                {'blocked_task_id': 'release', 'share': '1/1', 'kind': 'sole'},
                {'blocked_task_id': 'right', 'share': '1/1', 'kind': 'sole'},
            ],
        }])
        release = next(row for row in report['blocked_tasks'] if row['id'] == 'release')
        self.assertEqual(
            [(row['id'], row['status']) for row in release['direct_missing_prerequisites']],
            [('left', 'blocked'), ('right', 'blocked')],
        )
        self.assertEqual(release['frontier_prerequisite_ids'], ['source'])

    def test_shared_units_are_exact_and_ties_use_task_id(self):
        report = analyze_impact(state([
            task('zeta', [], 'stale'),
            task('alpha', [], 'checks_passed'),
            task('combine', ['zeta', 'alpha'], 'blocked'),
            task('publish', ['combine'], 'blocked'),
            task('independent', [], 'produced'),
        ]))
        self.assertEqual(report['allocated_impact_units'], '2/1')
        self.assertEqual(
            [(row['rank'], row['id'], row['impact_units'], row['role'])
             for row in report['ranked_frontier']],
            [(1, 'alpha', '1/1', 'shared'), (2, 'zeta', '1/1', 'shared')],
        )
        for row in report['ranked_frontier']:
            self.assertEqual([item['share'] for item in row['allocations']], ['1/2', '1/2'])
            self.assertEqual(row['downstream_reach']['blocked_task_ids'], ['combine', 'publish'])
        self.assertEqual(
            [(row['id'], row['frontier_for_blocked_tasks'], row['impact_units'])
             for row in report['next_tasks']],
            [('alpha', True, '1/1'), ('zeta', True, '1/1'),
             ('independent', False, '0/1')],
        )
        self.assertIn('not an effort estimate', report['interpretation']['limits'])
        self.assertIn('automatic acceptance', report['interpretation']['limits'])

    def test_dense_dag_reuses_each_tasks_frontier(self):
        tasks = [task('alpha', [], 'unclaimed'), task('zeta', [], 'stale')]
        for number in range(2, 100):
            tasks.append(task('node-%02d' % number,
                              [item['id'] for item in tasks], 'blocked'))
        report = analyze_impact(state(tasks))
        self.assertEqual(report['blocked_task_count'], 98)
        self.assertEqual(report['allocated_impact_units'], '98/1')
        self.assertEqual(
            [(row['id'], row['impact_units'], row['downstream_reach']['count'])
             for row in report['ranked_frontier']],
            [('alpha', '49/1', 98), ('zeta', '49/1', 98)],
        )


class ImpactProjectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rumbo impact ')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.owner = Engine(self.root, 'fixture-owner', 'human')
        self.worker = Engine(self.root, 'fixture-worker', 'worker')
        criteria = lambda name: [dict(id='content', kind='file_contains', value=name)]
        self.owner.execute('create_contract', dict(
            project_id='changing-impact', goal='Test current dependency projection',
            original_request='Exercise acceptance and artifact drift',
            decision_owner='fixture-owner', constraints=['Synthetic files only'],
            tasks=[
                dict(id='source', title='Approve source', dependencies=[],
                     acceptance=criteria('source-ok')),
                dict(id='middle', title='Build middle', dependencies=['source'],
                     acceptance=criteria('middle-ok')),
                dict(id='finish', title='Finish work', dependencies=['middle'],
                     acceptance=criteria('finish-ok')),
            ],
        ))

    def impact(self):
        snapshot = Engine(self.root, 'fixture-reader', 'viewer', read_only=True).snapshot()
        return analyze_impact(snapshot)

    def test_chain_frontier_changes_after_acceptance_and_returns_after_staleness(self):
        initial = self.impact()
        self.assertEqual(
            [(row['id'], row['impact_units']) for row in initial['ranked_frontier']],
            [('source', '2/1')],
        )
        self.worker.execute('claim_task', dict(
            task_id='source', contract_revision=1, lease_seconds=3600))
        source = self.root / 'source.txt'
        source.write_text('source-ok\n', encoding='utf-8')
        self.worker.execute('submit_artifact', dict(
            task_id='source', contract_revision=1, path='source.txt'))
        self.worker.execute('run_checks', dict(
            task_id='source', contract_revision=1, artifact_revision=1))
        self.owner.execute('decide', dict(
            task_id='source', contract_revision=1, artifact_revision=1,
            outcome='accepted', reason='Synthetic exact file reviewed'))

        accepted = self.impact()
        self.assertEqual(accepted['blocked_task_count'], 1)
        self.assertEqual(
            [(row['id'], row['impact_units']) for row in accepted['ranked_frontier']],
            [('middle', '1/1')],
        )
        self.assertEqual([row['id'] for row in accepted['next_tasks']], ['middle'])

        source.write_text('changed bytes\n', encoding='utf-8')
        stale = self.impact()
        self.assertEqual(
            [(row['id'], row['status'], row['impact_units'])
             for row in stale['ranked_frontier']],
            [('source', 'stale', '2/1')],
        )
        self.assertEqual(stale['blocked_task_count'], 2)
        self.assertEqual(stale['next_tasks'][0]['stale_reason'], 'Artifact bytes changed')

    def test_cli_uses_read_only_storage_and_returns_snapshot_identity(self):
        database = self.root / '.rumbo' / 'state.sqlite3'
        before = (database.read_bytes(), database.stat().st_mtime_ns,
                  database.stat().st_mode)
        process = subprocess.run(
            [sys.executable, '-m', 'rumbo', '--root', str(self.root),
             '--actor', 'impact-reader', 'impact'],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, '')
        report = json.loads(process.stdout)
        projected = Engine(self.root, 'fixture-reader', 'viewer', read_only=True).snapshot()
        self.assertEqual(report['snapshot']['ledger_head'], projected['ledger_head'])
        self.assertEqual(report['snapshot']['events_count'], projected['events_count'])
        self.assertEqual(
            (database.read_bytes(), database.stat().st_mtime_ns, database.stat().st_mode),
            before,
        )

    def test_cli_refuses_missing_project_without_creating_storage(self):
        empty = self.root / 'empty'
        empty.mkdir()
        process = subprocess.run(
            [sys.executable, '-m', 'rumbo', '--root', str(empty), 'impact'],
            text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(process.returncode, 2)
        self.assertIn('NO_CONTRACT', process.stderr)
        self.assertEqual(list(empty.iterdir()), [])

    def test_cli_refuses_an_existing_ledger_with_no_contract(self):
        empty = self.root / 'uninitialized'
        empty.mkdir()
        Engine(empty, 'viewer', 'viewer')
        result = subprocess.run([sys.executable, '-m', 'rumbo', '--root', str(empty), 'impact'],
                                text=True, capture_output=True, timeout=10)
        self.assertEqual((result.returncode, result.stdout), (2, ''))
        self.assertIn('NO_CONTRACT', result.stderr)


if __name__ == '__main__':
    unittest.main()
