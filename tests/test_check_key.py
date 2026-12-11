"""One local check intent can survive a lost reply without replacing evidence."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from rumbo.core import Engine, RumboError
from rumbo.protocol import Protocol, tool_definitions
from test_question_observation import notebook


class CheckKeyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.owner = Engine(self.root, 'editor', 'human')
        self.contract = notebook()
        self.owner.execute('create_contract', self.contract)
        self.worker = Engine(self.root, 'scribe', 'worker', create=False)
        self.path = self.root / 'notes.txt'
        self.path.write_text('chapter one')
        self.worker.execute('claim_task', dict(task_id='source', contract_revision=1, lease_seconds=300))
        self.worker.execute('submit_artifact', dict(task_id='source', contract_revision=1, path='notes.txt'))
        self.target = dict(task_id='source', contract_revision=1, artifact_revision=1)
        self.args = dict(self.target, check_key='batch-42')

    def run_check(self, worker=None, **edits):
        return (worker or self.worker).execute('run_checks', dict(self.args, **edits))

    def test_lost_reply_followed_by_approval_and_restart_preserves_dependent_work(self):
        self.run_check()
        accepted = self.owner.execute('decide', dict(self.target, outcome='accepted', reason='Reviewed chapter'))
        restarted = Engine(self.root, 'scribe', 'worker', create=False)
        replay = self.run_check(restarted)
        ack = replay.pop('check_ack')
        self.assertEqual(ack, dict(accepted['check_runs'][0], appended=False))
        self.assertEqual(ack['event_id'], 'e4')
        self.assertEqual(replay, accepted)
        self.assertEqual(self.owner.snapshot(), accepted)
        self.assertEqual(replay['tasks'][2]['status'], 'unclaimed')
        deliberate = self.run_check(check_key='batch-43')
        self.assertTrue(deliberate['check_ack']['appended'])
        self.assertEqual(deliberate['tasks'][2]['status'], 'blocked')
        self.assertEqual(deliberate['tasks'][3]['status'], 'checks_passed')

    def test_simultaneous_retries_append_once(self):
        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(self.run_check) for _ in range(2)]
            acks = [future.result()['check_ack'] for future in futures]
        self.assertEqual(sorted(a['appended'] for a in acks), [False, True])
        self.assertEqual({a['event_id'] for a in acks}, {'e4'})
        state = self.owner.snapshot()
        self.assertEqual(len(state['check_runs']), 1)
        self.assertEqual(len(state['tasks'][3]['evidence']), 1)
        self.assertNotIn('check_ack', state)

    def test_byte_drift_is_visible_and_failed_attempt_does_not_spend_a_key(self):
        self.path.write_text('different')
        with self.assertRaisesRegex(RumboError, 'ARTIFACT_CHANGED'):
            self.run_check()
        self.path.write_text('chapter one')
        first = self.run_check()
        self.path.unlink()
        retry = self.run_check()
        self.assertEqual(retry['ledger_head'], first['ledger_head'])
        self.assertFalse(retry['check_ack']['appended'])
        self.assertEqual(retry['tasks'][3]['status'], 'stale')
        self.assertEqual(retry['check_ack']['artifact_sha256'], first['tasks'][3]['artifact']['sha256'])

    def test_mismatched_intent_and_invalid_types_append_nothing(self):
        self.run_check()
        before = self.owner.checkpoint()
        for change in (dict(task_id='notes'), dict(artifact_revision=2), dict(contract_revision=2)):
            with self.subTest(change=change), self.assertRaisesRegex(RumboError, 'CHECK_KEY_CONFLICT'):
                self.run_check(**change)
        for change in (dict(check_key=''), dict(check_key=None), dict(check_key='a'*65),
                       dict(check_key='x/y'), dict(contract_revision=True), dict(artifact_revision=1.0)):
            with self.subTest(change=change), self.assertRaisesRegex(RumboError, 'BAD_INPUT'):
                self.run_check(**change)
        self.assertEqual(before, self.owner.checkpoint())

    def test_principals_do_not_alias_and_unkeyed_calls_keep_their_shape(self):
        legacy = self.worker.execute('run_checks', self.target)
        self.assertNotIn('check_ack', legacy)
        self.assertNotIn('check_runs', legacy)
        self.run_check()
        self.run_check(Engine(self.root, 'other', 'worker', create=False))
        self.run_check(Engine(self.root, 'scribe', 'reviewer', create=False))
        with self.assertRaisesRegex(RumboError, 'FORBIDDEN'):
            self.run_check(Engine(self.root, 'scribe', 'viewer', create=False))
        state = self.owner.snapshot()
        self.assertEqual(len(state['check_runs']), 3)
        self.assertEqual(len(state['tasks'][3]['evidence']), 4)

    def test_local_receipt_recovers_at_capacity_after_removal_without_new_work(self):
        first = self.run_check()
        self.contract['tasks'] = [self.contract['tasks'][1]]
        self.owner.execute('revise_contract', dict(contract=self.contract, expected_revision=1, reason='Index only'))
        before = self.owner.checkpoint()
        request = dict(jsonrpc='2.0', id=7, method='tools/call', params=dict(
            name='rumbo_run_checks', arguments=dict(self.args, response_mode='receipt')))
        protocol = Protocol(self.worker, check_keys=True)
        with patch('rumbo.core.MAX_EVENTS', before['events_count']):
            receipt = protocol.dispatch(request)['result']['structuredContent']
        self.assertEqual(receipt['kind'], 'rumbo.check_receipt.v1')
        self.assertEqual(receipt['check_ack'], dict(first['check_ack'], appended=False))
        self.assertEqual(receipt['ledger']['head'], before['ledger_head'])
        self.assertFalse(receipt['complete'])
        self.assertNotIn('task_status', receipt)
        self.assertEqual(before, self.owner.checkpoint())
        request['params']['arguments']['task_id'] = 'index'
        conflict = protocol.dispatch(request)['result']
        self.assertTrue(conflict['isError'])
        self.assertEqual(conflict['structuredContent']['code'], 'CHECK_KEY_CONFLICT')

    def test_remote_profile_neither_offers_nor_accepts_keys(self):
        tool = next(t for t in tool_definitions(oauth=True) if t['name'] == 'rumbo_run_checks')
        self.assertNotIn('check_key', tool['inputSchema']['properties'])
        before = self.owner.checkpoint()
        result = Protocol(self.worker, oauth=True).dispatch(dict(jsonrpc='2.0', id=1, method='tools/call',
            params=dict(name='rumbo_run_checks', arguments=self.args)))['result']
        self.assertTrue(result['isError'])
        self.assertEqual(before, self.owner.checkpoint())

    def test_cli_reuses_key_across_processes(self):
        command = [sys.executable, '-m', 'rumbo', '--root', str(self.root), '--actor', 'scribe',
                   'call', 'run_checks', '--json', json.dumps(self.args)]
        first, second = [json.loads(subprocess.check_output(command, timeout=10)) for _ in range(2)]
        self.assertTrue(first['check_ack']['appended'])
        self.assertFalse(second['check_ack']['appended'])
        self.assertEqual(first['ledger_head'], second['ledger_head'])
