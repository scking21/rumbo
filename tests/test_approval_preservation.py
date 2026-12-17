"""Retain a previously accepted basis during a mixed verify/record task on the local launcher."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from rumbo.core import Engine
from rumbo.registry import register_project


def launcher_protocol():
    path = Path(__file__).resolve().parents[1] / 'openai-plugin/rumbo/scripts/run_mcp.py'
    spec = importlib.util.spec_from_file_location('local_approval_launcher', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ApprovalProtocol


class ApprovalPreservationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.project = root / 'project'
        self.project.mkdir()
        data = root / 'plugin-data'
        data.mkdir(mode=0o700)
        self.owner = Engine(self.project, 'editor', 'human')
        maker = Engine(self.project, 'maker', 'worker')
        tasks = [dict(id=name, title=name, dependencies=deps,
                      acceptance=[dict(id='text',kind='file_contains',value='pass')])
                 for name,deps in [('catalog',[]), ('binder',['catalog']), ('insert',[])]]
        self.owner.execute('create_contract', dict(project_id='book', goal='Keep catalog acceptance and check the insert',
            original_request='Verify the catalog; record insert checks.', decision_owner='editor', constraints=[], tasks=tasks))
        for task in tasks:
            name = task['id']
            path = name+'.txt'
            (self.project/path).write_text('pass')
            maker.execute('claim_task', dict(task_id=name, contract_revision=1, lease_seconds=3600))
            maker.execute('submit_artifact', dict(task_id=name, contract_revision=1, path=path))
            if name != 'insert':
                maker.execute('run_checks', self.target(name))
                self.owner.execute('decide', dict(self.target(name), outcome='accepted', reason='Inspected'))
        register_project(data, 'book', self.project)
        self.data = data
        self.worker = launcher_protocol()(data)
        self.call('rumbo_connect_project', alias='book')
        self.addCleanup(self.worker.engine.close)

    @staticmethod
    def target(task):
        return dict(task_id=task, contract_revision=1, artifact_revision=1)

    def call(self, tool, **args):
        return self.worker.dispatch(dict(jsonrpc='2.0', id=1, method='tools/call',
            params=dict(name=tool, arguments=args)))['result']

    def test_mixed_intent_and_deliberately_revised_instruction(self):
        catalog, insert = self.target('catalog'), self.target('insert')
        before = self.owner.snapshot()
        verified = self.call('rumbo_verify_checks', **catalog, preserve_approval=True)['structuredContent']
        token = verified['approval_preservation']['record_after_verification']
        held = self.call('rumbo_run_checks', **catalog)
        self.assertEqual(held['structuredContent']['code'], 'APPROVAL_PRESERVED')
        self.assertEqual(before, self.owner.snapshot())
        self.assertFalse(self.call('rumbo_run_checks', **insert)['isError'])
        state = self.owner.snapshot()
        self.assertEqual([t['status'] for t in state['tasks']], ['accepted', 'accepted', 'checks_passed'])
        self.assertFalse(self.call('rumbo_run_checks', **catalog, record_after_verification=token)['isError'])
        recorded = self.owner.snapshot()
        self.assertEqual([t['status'] for t in recorded['tasks']], ['checks_passed', 'blocked', 'checks_passed'])
        self.assertEqual(recorded['events_count'], before['events_count'] + 2)
        repeated = self.call('rumbo_run_checks', **catalog, record_after_verification=token)
        self.assertEqual(repeated['structuredContent']['code'], 'APPROVAL_PRESERVED')
        self.assertEqual(self.owner.snapshot(), recorded)

    def test_keyed_recording_respects_the_one_use_override_and_can_be_found_after_restart(self):
        catalog = self.target('catalog')
        verified = self.call('rumbo_verify_checks', **catalog, preserve_approval=True)['structuredContent']
        args = dict(catalog, check_key='correction-1', response_mode='receipt')
        before = self.owner.checkpoint()
        blocked = self.call('rumbo_run_checks', **args)
        self.assertEqual(blocked['structuredContent']['code'], 'APPROVAL_PRESERVED')
        self.assertEqual(before, self.owner.checkpoint())
        args['record_after_verification'] = verified['approval_preservation']['record_after_verification']
        ack = self.call('rumbo_run_checks', **args)['structuredContent']['check_ack']
        self.assertTrue(ack.pop('appended'))
        after = self.owner.checkpoint()
        self.assertEqual(after['events_count'], before['events_count'] + 1)
        spent = self.call('rumbo_run_checks', **args)
        self.assertEqual(spent['structuredContent']['code'], 'APPROVAL_PRESERVED')
        self.worker = launcher_protocol()(self.data)
        self.call('rumbo_connect_project', alias='book')
        self.addCleanup(self.worker.engine.close)
        self.assertNotEqual(self.worker.actor, ack['actor'])
        self.assertEqual(self.call('rumbo_state')['structuredContent']['check_runs'], [ack])
        self.assertEqual(after, self.owner.checkpoint())

    def reconnect(self):
        self.worker = launcher_protocol()(self.data)
        self.call('rumbo_connect_project', alias='book')
        self.addCleanup(self.worker.engine.close)

    def test_new_worker_cannot_blindly_replay_a_key_over_approval(self):
        target = self.target('catalog')
        args = dict(target, check_key='lost-reply', response_mode='receipt')
        self.call('rumbo_run_checks', **args)  # Reply lost, but the event made it to disk.
        accepted = self.owner.execute('decide', dict(target, outcome='accepted', reason='Reviewed again'))
        original = accepted['check_runs'][0]
        self.assertEqual(accepted['tasks'][0]['status'], 'accepted')
        self.assertNotEqual(accepted['tasks'][1]['status'], 'blocked')
        same = self.call('rumbo_run_checks', **args)['structuredContent']['check_ack']
        self.assertEqual(same, dict(original, appended=False))

        self.reconnect()
        self.assertNotEqual(self.worker.actor, original['actor'])
        for mode in ('receipt', 'snapshot'):
            retry = self.call('rumbo_run_checks', **dict(args, response_mode=mode))
            self.assertTrue(retry['isError'])
            self.assertEqual(retry['structuredContent'], dict(code='CHECK_KEY_CONFLICT',
                             recovery=dict(tool='rumbo_state', arguments={})))
        self.assertEqual(self.call('rumbo_state')['structuredContent'], accepted)
        verified = self.call('rumbo_verify_checks', **target, preserve_approval=True)['structuredContent']
        self.assertFalse(verified['recorded'])
        self.assertEqual(self.owner.snapshot(), accepted)

        # An explicitly requested new recording is still a separate actor's event.
        token = verified['approval_preservation']['record_after_verification']
        fresh = self.call('rumbo_run_checks', **args, record_after_verification=token)
        ack = fresh['structuredContent']['check_ack']
        self.assertTrue(ack['appended'])
        self.assertEqual(ack['actor'], self.worker.actor)
        self.assertNotEqual(ack['event_id'], original['event_id'])
        self.assertEqual(self.owner.snapshot()['events_count'], accepted['events_count'] + 1)

    def test_autosave_between_projection_and_check_cannot_hide_approval(self):
        target = self.target('catalog')
        args = dict(target, check_key='lost-during-save')
        self.assertFalse(self.call('rumbo_run_checks', **args)['isError'])
        accepted = self.owner.execute('decide', dict(target, outcome='accepted', reason='Reviewed again'))
        self.reconnect()
        file = self.project / 'catalog.txt'
        file.write_text('temporary')
        mismatch = self.call('rumbo_run_checks', **args)
        self.assertTrue(mismatch['content'][0]['text'].startswith('ARTIFACT_CHANGED:'))
        digest = self.worker.engine._digest_artifact
        observed = []

        def finish_save(artifact):
            result = digest(artifact)
            if artifact['path'] == file.name:
                observed.append(result[0] == artifact['sha256'])
                if len(observed) == 1:
                    file.write_text('pass')
            return result

        with patch.object(self.worker.engine, '_digest_artifact', finish_save):
            retry = self.call('rumbo_run_checks', **args)
        self.assertEqual(observed[:2], [False, True])
        self.assertTrue(retry['isError'])
        self.assertEqual(retry['structuredContent']['code'], 'CHECK_KEY_CONFLICT')
        self.assertEqual(self.owner.snapshot(), accepted)

    def test_independent_worker_keys_do_not_collide_outside_the_accepted_target(self):
        target = self.target('insert')
        args = dict(target, check_key='batch')
        self.assertFalse(self.call('rumbo_run_checks', **args)['isError'])
        self.reconnect()
        self.assertTrue(self.call('rumbo_run_checks', **args)['structuredContent']['check_ack']['appended'])
        self.reconnect()
        catalog = self.target('catalog')
        self.assertFalse(self.call('rumbo_run_checks', **catalog, check_key='batch')['isError'])
        self.owner.execute('decide', dict(catalog, outcome='accepted', reason='Rechecked'))
        self.assertFalse(self.call('rumbo_run_checks', **catalog, check_key='new-run')['isError'])

    def test_correcting_rejected_options_preserves_one_use(self):
        catalog = self.target('catalog')
        before = self.owner.snapshot()
        observation = self.call('rumbo_verify_checks', **catalog, preserve_approval=True)
        token = observation['structuredContent']['approval_preservation']['record_after_verification']
        request = dict(catalog, record_after_verification=token)
        for bad_options, expected in (({'response_mode': 'compact'}, 'BAD_INPUT'),
                                      ({'format': 'receipt'}, 'UNKNOWN_FIELD')):
            with self.subTest(options=bad_options):
                rejected = self.call('rumbo_run_checks', **request, **bad_options)
                self.assertTrue(rejected['isError'])
                self.assertTrue(rejected['content'][0]['text'].startswith(expected + ':'))
                self.assertEqual(self.owner.snapshot(), before)
        recorded = self.call('rumbo_run_checks', **request, response_mode='receipt')
        self.assertFalse(recorded['isError'])
        after = self.owner.snapshot()
        self.assertEqual(after['events_count'], before['events_count'] + 1)
        self.assertEqual([t['status'] for t in after['tasks']], ['checks_passed', 'blocked', 'produced'])
        repeated = self.call('rumbo_run_checks', **request)
        self.assertEqual(repeated['structuredContent']['code'], 'APPROVAL_PRESERVED')
        self.assertEqual(self.owner.snapshot(), after)

    def test_rotated_token_and_project_identity_boundary(self):
        catalog = self.target('catalog')
        def token():
            return self.call('rumbo_verify_checks', **catalog, preserve_approval=True)['structuredContent']['approval_preservation']['record_after_verification']
        old, current = token(), token()
        self.assertNotEqual(old, current)
        self.assertEqual(self.call('rumbo_run_checks', **catalog, record_after_verification=old)['structuredContent']['code'],
                         'APPROVAL_PRESERVED')
        self.project.rename(self.project.with_name('moved'))
        for args in (catalog, dict(catalog, record_after_verification=current)):
            with self.subTest(override='record_after_verification' in args):
                self.assertEqual(self.call('rumbo_run_checks', **args)['structuredContent']['code'], 'PROJECT_CHANGED')

    def across_workers(self, *workers):
        channels = []
        for _ in workers:
            worker = launcher_protocol()(self.data)
            def call(tool, _worker=worker, **args):
                return _worker.dispatch(dict(jsonrpc='2.0', id=1, method='tools/call',
                    params=dict(name=tool, arguments=args)))['result']
            self.assertFalse(call('rumbo_connect_project', alias='book')['isError'])
            self.addCleanup(worker.engine.close)
            channels.append(call)
        return channels

    def observed(self, call, target, *, return_id=False, **extra):
        if extra:
            data = call('rumbo_replace_check_observation', **target, **extra)
        else:
            data = call('rumbo_verify_checks', **target, preserve_approval=True)
        self.assertFalse(data['isError'], data)
        observation = data['structuredContent']['approval_preservation']
        return observation['observation_id' if return_id else 'record_after_verification']

    def test_explicit_replacement_rejects_delayed_override_without_a_ledger_write(self):
        old, peer, new = self.across_workers('old', 'peer', 'new')
        target = self.target('catalog')
        old_observation = old('rumbo_verify_checks', **target, preserve_approval=True)['structuredContent']['approval_preservation']
        peer_token = self.observed(peer, target)
        before = self.owner.snapshot()
        selected = old_observation['observation_id']
        self.observed(new, target, supersede_observation_id=selected)
        newer_token = self.observed(new, target, supersede_observation_id=selected)
        self.assertEqual(self.owner.snapshot(), before)
        result = old('rumbo_run_checks', **target, record_after_verification=old_observation['record_after_verification'])
        self.assertEqual(result['structuredContent']['code'], 'STALE_CHECK_OBSERVATION')
        self.assertEqual(self.owner.snapshot(), before)
        self.assertFalse(new('rumbo_run_checks', **target, record_after_verification=newer_token)['isError'])
        self.assertFalse(peer('rumbo_run_checks', **target, record_after_verification=peer_token)['isError'])
        self.assertEqual(self.owner.snapshot()['events_count'], before['events_count'] + 2)

    def test_ordinary_coexistence_and_other_task_observation_are_not_retired(self):
        old, new = self.across_workers('old', 'new')
        catalog = self.target('catalog')
        insert = self.target('insert')
        self.assertFalse(old('rumbo_run_checks', **insert)['isError'])
        self.owner.execute('decide', dict(insert, outcome='accepted', reason='Inspected independent insert'))
        one = self.observed(old, catalog)
        two = self.observed(new, catalog)
        self.assertFalse(old('rumbo_run_checks', **catalog, record_after_verification=one)['isError'])
        self.assertFalse(new('rumbo_run_checks', **catalog, record_after_verification=two)['isError'])
        self.owner.execute('decide', dict(catalog, outcome='accepted', reason='Reinspected catalog'))
        other = self.observed(old, insert)
        old_catalog = self.observed(old, catalog, return_id=True)
        self.observed(new, catalog, supersede_observation_id=old_catalog)
        self.assertFalse(old('rumbo_run_checks', **insert, record_after_verification=other)['isError'])

    def test_invalid_explicit_replacement_never_retires_a_valid_observation(self):
        old, new = self.across_workers('old', 'new')
        target = self.target('catalog')
        one = self.observed(old, target)
        before = self.owner.snapshot()
        wrong_id = self.observed(old, self.target('binder'), return_id=True)
        for args in (dict(target, supersede_observation_id=True),
                     dict(target, supersede_observation_id=wrong_id),
                     dict(target, supersede_observation_id=one),
                     dict(target, supersede_observation_id=wrong_id, preserve_approval=True)):
            self.assertTrue(new('rumbo_replace_check_observation', **args)['isError'])
        self.assertTrue(new('rumbo_verify_checks', **target, supersede_observation_id=wrong_id)['isError'])
        self.assertEqual(self.owner.snapshot(), before)
        self.assertFalse(old('rumbo_run_checks', **target, record_after_verification=one)['isError'])

    def test_reconnect_and_backup_restore_after_named_replacement(self):
        from rumbo.backup import backup_project, restore_project
        old, new = self.across_workers('old', 'new')
        target = self.target('catalog')
        observation = self.observed(old, target, return_id=True)
        before = self.owner.snapshot()
        self.observed(new, target, supersede_observation_id=observation)
        self.assertEqual(new('rumbo_state')['structuredContent']['ledger_head'], before['ledger_head'])
        fresh, = self.across_workers('fresh')
        self.assertEqual(fresh('rumbo_state')['structuredContent']['ledger_head'], before['ledger_head'])
        archive = self.project.parent / 'backup.zip'
        out = self.project.parent / 'restored'
        backup_project(self.project, archive)
        restore_project(archive, out)
        restored = Engine(out, 'maker-restored', 'worker', create=False)
        self.assertEqual(restored.snapshot()['ledger_head'], before['ledger_head'])
        from rumbo.core import RumboError
        with self.assertRaisesRegex(RumboError, 'STALE_CHECK_OBSERVATION'):
            restored.execute('run_checks', target, check_observation_id=observation)
        self.assertEqual(restored.snapshot()['ledger_head'], before['ledger_head'])
        register_project(self.data, 'restored', out)

    def test_unknown_schema_still_rejected_by_both_operator_and_installed_paths(self):
        import sqlite3
        from rumbo.backup import backup_project
        from rumbo.core import RumboError
        with sqlite3.connect(self.owner.db_path) as database:
            database.execute('CREATE TABLE sqlitex_unrelated(note TEXT)')
        with self.assertRaisesRegex(RumboError, 'LEDGER_INVALID'):
            register_project(self.data, 'unexpected', self.project)
        with self.assertRaisesRegex(RumboError, 'BACKUP_INVALID'):
            backup_project(self.project, self.project.parent / 'unexpected.zip')
