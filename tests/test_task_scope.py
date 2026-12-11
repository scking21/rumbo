"""Per-task staleness: revision_scope "task" makes only the changed task's work stale."""
import copy
from pathlib import Path
import tempfile
import unittest

from rumbo.core import Engine, RumboError, task_fingerprint

REQUEST = 'Export the report as CSV. Keep the column order exactly as it is today. Do not add new dependencies.'


def task(task_id, acceptance, dependencies=()):
    return dict(id=task_id, title='Task ' + task_id, dependencies=list(dependencies), acceptance=acceptance)


def contract(tasks, **extra):
    return dict(project_id='sample', goal='CSV export', original_request=REQUEST, decision_owner='owner',
                constraints=['Column order unchanged'],
                tasks=tasks, **extra)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.owner = Engine(self.root, 'owner', 'human')
        self.worker = None  # created once the owner's contract starts the ledger

    def start(self, data):
        self.owner.execute('create_contract', data)
        self.worker = Engine(self.root, 'worker', 'worker', create=False)

    def accept_file(self, task_id, name, text='ok'):
        (self.root/name).write_text(text)
        rev = self.owner.snapshot()['contract_revision']
        self.worker.execute('claim_task', dict(task_id=task_id, contract_revision=rev, lease_seconds=300))
        state = self.worker.execute('submit_artifact', dict(task_id=task_id, contract_revision=rev, path=name))
        art = next(t for t in state['tasks'] if t['id'] == task_id)['artifact']['revision']
        self.worker.execute('run_checks', dict(task_id=task_id, contract_revision=rev, artifact_revision=art))
        return self.owner.execute('decide', dict(task_id=task_id, contract_revision=rev, artifact_revision=art, outcome='accepted', reason='Looks right'))


def status(state):
    return {t['id']: t['status'] for t in state['tasks']}


class PerTaskStalenessTests(Base):
    def tasks(self):
        return [task('a', [dict(id='c', kind='file_contains', value='ok')]),
                task('b', [dict(id='c', kind='file_contains', value='ok')])]

    def reword_b(self, data):
        changed = copy.deepcopy(data)
        changed['tasks'][1]['title'] = 'Task b, reworded'
        return self.owner.execute('revise_contract', dict(contract=changed, expected_revision=1, reason='Reword b only'))

    def test_default_scope_keeps_whole_contract_staleness(self):
        data = contract(self.tasks())
        self.start(data)
        self.accept_file('a', 'a.txt'); self.accept_file('b', 'b.txt')
        self.assertEqual(status(self.reword_b(data)), {'a': 'stale', 'b': 'stale'})

    def test_task_scope_only_stales_the_changed_task(self):
        data = contract(self.tasks(), revision_scope='task')
        self.start(data)
        self.accept_file('a', 'a.txt'); self.accept_file('b', 'b.txt')
        state = self.reword_b(data)
        self.assertEqual(status(state), {'a': 'accepted', 'b': 'stale'})
        b = next(t for t in state['tasks'] if t['id'] == 'b')
        self.assertIn('agreed definition', b['stale_reason'])
        # The current fingerprint is exposed, so readers can mark b's old records as historical.
        self.assertNotEqual(b['task_fingerprint'], b['artifact']['task_fingerprint'])
        self.assertTrue(all(e['task_fingerprint'] != b['task_fingerprint'] for e in b['evidence'] + b['decisions']))
        # b is redone under the new revision and accepted again; a is untouched.
        self.assertEqual(status(self.accept_file('b', 'b.txt')), {'a': 'accepted', 'b': 'accepted'})

    def test_owner_removal_keeps_unrelated_live_worker_and_exact_approval(self):
        data = contract(self.tasks() + [task('c', [dict(id='c', kind='file_contains', value='ok')])],
                        revision_scope='task')
        self.start(data)
        accepted = self.accept_file('b', 'b.txt')['tasks'][1]
        clock = [1000]
        self.owner = Engine(self.root, 'owner', 'human', clock=lambda: clock[0])
        self.worker = Engine(self.root, 'worker', 'worker', clock=lambda: clock[0])
        for task_id in ('a', 'c'):
            self.worker.execute('claim_task', dict(task_id=task_id, contract_revision=1, lease_seconds=60))
        revised = copy.deepcopy(data)
        revised['tasks'].pop(0)
        clock[0] += 10
        self.owner.execute('revise_contract', dict(contract=revised, expected_revision=1, reason='Remove first task'))
        restarted = Engine(self.root, 'worker', 'worker', clock=lambda: clock[0], create=False)
        by_id = {t['id']: t for t in restarted.snapshot()['tasks']}
        self.assertEqual(set(by_id), {'b', 'c'})
        self.assertEqual(by_id['b']['status'], 'accepted')
        self.assertEqual(by_id['b']['decisions'], accepted['decisions'])
        self.assertEqual(by_id['c']['lease'], dict(actor='worker', contract_revision=2, expires_at=1060))
        other = Engine(self.root, 'other', 'worker', clock=lambda: clock[0], create=False)
        with self.assertRaisesRegex(RumboError, 'LEASE_CONFLICT'):
            other.execute('claim_task', dict(task_id='c', contract_revision=2, lease_seconds=30))
        (self.root/'c.txt').write_text('ok')
        with self.assertRaisesRegex(RumboError, 'STALE_CONTRACT'):
            restarted.execute('submit_artifact', dict(task_id='c', contract_revision=1, path='c.txt'))
        with self.assertRaisesRegex(RumboError, 'UNKNOWN_TASK'):
            restarted.execute('claim_task', dict(task_id='a', contract_revision=2, lease_seconds=30))
        result = restarted.execute('submit_artifact', dict(task_id='c', contract_revision=2, path='c.txt'))
        self.assertEqual(result['tasks'][1]['status'], 'produced')
        clock[0] = 1060
        self.assertIsNone(restarted.snapshot()['tasks'][1]['lease'])

    def test_no_lease_carryover_when_shared_authorization_changes_or_scope_switches(self):
        for key, value in [('original_request','New original request'),('demo',True),('revision_scope','contract')]:
            with self.subTest(key=key):
                with tempfile.TemporaryDirectory() as folder:
                    owner = Engine(folder,'owner','human',clock=lambda:1000)
                    worker = Engine(folder,'worker','worker',clock=lambda:1000)
                    data = contract(self.tasks(),revision_scope='task')
                    owner.execute('create_contract',data)
                    worker.execute('claim_task',dict(task_id='a',contract_revision=1,lease_seconds=60))
                    change = copy.deepcopy(data); change[key] = value
                    out = owner.execute('revise_contract',dict(contract=change,expected_revision=1,reason='Change shared scope'))
                    self.assertIsNone(out['tasks'][0]['lease'])

    def test_transitive_dependency_change_drops_otherwise_unchanged_active_lease(self):
        data = contract([task(name, [dict(id='c',kind='file_contains',value='ok')], deps)
                         for name,deps in [('a',()),('b',('a',)),('c',('b',)),('d',())]],
                         revision_scope='task')
        self.start(data)
        self.accept_file('a','a.txt')
        self.accept_file('b','b.txt')
        for name in ('c','d'):
            self.worker.execute('claim_task',dict(task_id=name,contract_revision=1,lease_seconds=60))
        change = copy.deepcopy(data); change['tasks'][0]['title'] = 'New prerequisite'
        out=self.owner.execute('revise_contract',dict(contract=change,expected_revision=1,reason='Change upstream'))
        by_id={t['id']:t for t in out['tasks']}
        self.assertIsNone(by_id['c']['lease'])
        self.assertEqual(by_id['d']['lease']['actor'],'worker')

    def test_old_unmarked_revision_still_clears_lease_during_replay(self):
        from unittest.mock import patch
        data = contract(self.tasks(),revision_scope='task')
        self.start(data)
        self.worker.execute('claim_task',dict(task_id='a',contract_revision=1,lease_seconds=60))
        with patch('rumbo.core.unchanged_lease_scope',return_value=set()):
            self.reword_b(data)
        restarted=Engine(self.root,'owner','human')
        self.assertIsNone(restarted.snapshot()['tasks'][0]['lease'])

    def test_task_scope_still_stales_everything_when_shared_constraints_change(self):
        data = contract(self.tasks(), revision_scope='task')
        self.start(data)
        self.accept_file('a', 'a.txt'); self.accept_file('b', 'b.txt')
        changed = copy.deepcopy(data); changed['constraints'] = []
        state = self.owner.execute('revise_contract', dict(contract=changed, expected_revision=1, reason='Drop constraint'))
        self.assertEqual(status(state), {'a': 'stale', 'b': 'stale'})

    def test_dropping_task_scope_returns_to_contract_staleness(self):
        data = contract(self.tasks(), revision_scope='task')
        self.start(data)
        self.accept_file('a', 'a.txt')
        changed = copy.deepcopy(data); del changed['revision_scope']
        state = self.owner.execute('revise_contract', dict(contract=changed, expected_revision=1, reason='Back to default'))
        self.assertNotIn('revision_scope', state)
        self.assertEqual(status(state)['a'], 'stale')

    def test_fingerprint_ignores_progress_fields(self):
        data = contract(self.tasks(), revision_scope='task')
        state = self.owner.execute('create_contract', data)
        before = task_fingerprint(state, state['tasks'][0])
        state['tasks'][0]['lease'] = dict(actor='x', expires_at=1, contract_revision=1)
        self.assertEqual(task_fingerprint(state, state['tasks'][0]), before)

    def test_requests_follow_their_task_under_task_scope(self):
        data = contract(self.tasks(), revision_scope='task')
        self.start(data)
        self.worker.execute('request_decision', dict(task_id='a', question='Is a ready?'))
        self.worker.execute('request_decision', dict(task_id='b', question='Is b ready?'))
        state = self.reword_b(data)
        current = {t['id']: t['task_fingerprint'] for t in state['tasks']}
        same = {r['task_id']: r['task_fingerprint'] == current[r['task_id']] for r in state['requests']}
        self.assertEqual(same, {'a': True, 'b': False})

    def test_stale_artifact_error_names_the_task_change(self):
        data = contract(self.tasks(), revision_scope='task')
        self.start(data)
        self.accept_file('b', 'b.txt')
        self.reword_b(data)
        with self.assertRaises(RumboError) as caught:
            self.worker.execute('run_checks', dict(task_id='b', contract_revision=2, artifact_revision=1))
        self.assertIn("not registered under task b's current agreed definition", str(caught.exception))


class FingerprintCostTests(Base):
    def test_projection_computes_each_task_fingerprint_once(self):
        from unittest import mock
        import rumbo.core as core
        checks = [dict(id='c%d' % i, kind='file_contains', value='ok') for i in range(5)]
        self.start(contract([task('a', checks)], revision_scope='task'))
        (self.root/'a.txt').write_text('ok')
        self.worker.execute('claim_task', dict(task_id='a', contract_revision=1, lease_seconds=300))
        self.worker.execute('submit_artifact', dict(task_id='a', contract_revision=1, path='a.txt'))
        for _ in range(10):
            self.worker.execute('run_checks', dict(task_id='a', contract_revision=1, artifact_revision=1))
        with mock.patch.object(core, 'task_fingerprint', wraps=core.task_fingerprint) as counted:
            self.assertEqual(status(self.owner.snapshot())['a'], 'checks_passed')
        # One for the exposed fingerprint and one per record test, not one per record.
        self.assertLessEqual(counted.call_count, 3)


if __name__ == "__main__":
    unittest.main()
