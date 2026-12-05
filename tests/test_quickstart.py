"""Execute the published quickstarts against disposable synthetic projects.

Only this test supplies terminal confirmations for its synthetic owner. It does
not change the CLI's real-user confirmation requirement or use a bypass flag.
"""
import json
import os
from pathlib import Path
import pty
import re
import select
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

from rumbo.core import Engine


ROOT = Path(__file__).resolve().parents[1]


class QuickstartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='rumbo quickstart ')
        self.addCleanup(self.tmp.cleanup)
        self.env = dict(os.environ, TMPDIR=self.tmp.name,
                        PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ.get('PATH', ''))

    def blocks(self, relative_path, section=None):
        path = ROOT / relative_path
        self.assertTrue(path.is_file(), 'The linked, runnable quickstart must exist')
        source = path.read_text(encoding='utf-8')
        if section:
            source = source.split('## ' + section + '\n', 1)[1].split('\n## ', 1)[0]
        blocks = re.findall(r'^```sh\n(.*?)^```', source, re.M | re.S)
        self.assertTrue(blocks, 'Quickstart needs executable shell commands')
        return '\n'.join(blocks)

    def read_until(self, process, output, predicate):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if predicate(output):
                return output
            ready, _, _ = select.select([process.stdout], [], [], 0.1)
            if ready:
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    self.fail('Quickstart ended before the expected result:\n' + output.decode())
                output += chunk
        self.fail('Quickstart timed out:\n' + output.decode())

    def launch(self, script, stdin=subprocess.DEVNULL):
        # Terminate the whole shell/server group, including on assertion failure.
        import signal
        process = subprocess.Popen(
            ['sh', '-eu', '-c', script], cwd=ROOT, env=self.env, stdin=stdin,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
        )

        def close():
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=5)
            process.stdout.close()

        self.addCleanup(close)
        return process

    def test_readme_demo_uses_fresh_root_and_serves_synthetic_state(self):
        script = self.blocks('README.md', 'Try the deterministic demo')
        # Prevent an old fixed /tmp path from escaping this test's isolated fixture.
        self.assertIn('mktemp -d', script, 'Every demo run needs a fresh empty directory')
        roots = []
        for _ in range(2):
            process = self.launch(script)
            output = self.read_until(process, b'', lambda data: re.search(
                rb'Rumbo HTTP listening on 127\.0\.0\.1:\d+\n', data))
            port = re.search(rb'Rumbo HTTP listening on 127\.0\.0\.1:(\d+)', output)[1].decode()
            with urlopen('http://127.0.0.1:' + port + '/', timeout=5) as response:
                self.assertIn(b'<html', response.read())
            with urlopen('http://127.0.0.1:' + port + '/api/state', timeout=5) as response:
                state = json.load(response)
            self.assertTrue(state['demo'])
            self.assertEqual(state['project_id'], 'synthetic-csv-demo')
            self.assertEqual({task['status'] for task in state['tasks']},
                             {'accepted', 'produced', 'checks_passed', 'stale', 'unclaimed', 'blocked'})
            roots.append(set(Path(self.tmp.name).glob('rumbo-demo.*')))
        self.assertEqual(len(roots[0]), 1)
        self.assertEqual(len(roots[1] - roots[0]), 1)

    def test_local_quickstart_runs_from_contract_through_human_acceptance(self):
        script = self.blocks('docs/QUICKSTART.md')
        script += '\nprintf "\\nQUICKSTART_ROOT=%s\\n" "$project_root"\n'
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        try:
            process = self.launch(script, stdin=slave)
        finally:
            os.close(slave)
        output = b''
        for action in ('create_contract', 'decide'):
            prompt = ('As the human decision owner, type CONFIRM ' + action + ': ').encode()
            output = self.read_until(process, output, lambda data: prompt in data)
            os.write(master, ('CONFIRM ' + action + '\n').encode())
        remainder, _ = process.communicate(timeout=15)
        output += remainder
        self.assertEqual(process.returncode, 0, output.decode())
        root = Path(re.search(rb'\nQUICKSTART_ROOT=(.+)\n', output)[1].decode())
        self.assertEqual(root.parent, Path(self.tmp.name))
        self.assertIn('.rumbo/', (root / '.gitignore').read_text())
        state = Engine(root, 'test-observer', 'viewer').snapshot()
        self.assertEqual(state['project_id'], 'quickstart-csv')
        self.assertEqual(state['contract_revision'], 1)
        task, = state['tasks']
        self.assertEqual(task['id'], 'export')
        self.assertEqual(task['status'], 'accepted')
        self.assertEqual(task['artifact']['path'], 'export.csv')
        self.assertEqual(task['artifact']['revision'], 1)
        self.assertEqual((root / 'export.csv').read_text(), 'name,amount\nDemo,5\n')
        self.assertEqual(task['evidence'][0]['outcome'], 'pass')
        self.assertEqual(task['decisions'][-1]['actor'], 'quickstart-owner')
        # The local workflow observes later local-file changes without uploading.
        (root / 'export.csv').write_text('changed after the quickstart\n')
        self.assertEqual(Engine(root, 'test-observer', 'viewer').snapshot()['tasks'][0]['status'], 'stale')

    def owner_review_fixture(self):
        root = Path(self.tmp.name)
        owner = Engine(root, 'fixture-owner', 'human')
        worker = Engine(root, 'fixture-worker', 'worker')
        reviewer = Engine(root, 'fixture-reviewer', 'reviewer')
        owner.execute('create_contract', dict(
            project_id='review-workflow', goal='Review the exact synthetic output',
            original_request='Inspect one synthetic summary', decision_owner=owner.actor,
            constraints=['Keep input synthetic'], tasks=[
                dict(id='summary', title='Deliver the summary', dependencies=[],
                     acceptance=[dict(id='review', kind='manual_review',
                                      prompt='Check the summary includes every fixture value')]),
                dict(id='other-task', title='Independent task', dependencies=[],
                     acceptance=[dict(id='text', kind='file_contains', value='other')]),
            ],
        ))
        worker.execute('claim_task', dict(task_id='summary', contract_revision=1, lease_seconds=3600))
        (root / 'summary.txt').write_text('Synthetic summary', encoding='utf-8')
        worker.execute('submit_artifact', dict(task_id='summary', contract_revision=1, path='summary.txt'))
        identity = dict(task_id='summary', contract_revision=1, artifact_revision=1)
        reviewer.execute('submit_review', dict(
            identity, check_id='review', outcome='pass', detail='Initial assertion covers all fixture values',
        ))
        owner.execute('decide', dict(identity, outcome='rejected', reason='Prior owner decision to revisit'))
        return owner, worker, reviewer, identity

    def launch_owner_decision(self, owner, decision):
        path = owner.root / 'decision.json'
        path.write_text(json.dumps(decision), encoding='utf-8')
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        try:
            process = self.launch(shlex.join([
                sys.executable, '-m', 'rumbo', '--root', str(owner.root), 'operator',
                'decide', '--owner', owner.actor, '--file', str(path),
            ]), stdin=slave)
        finally:
            os.close(slave)
        return process, master

    def await_owner_decision_prompt(self, process):
        prompt = b'As the human decision owner, type CONFIRM decide: '
        return self.read_until(process, b'', lambda data: prompt in data)

    def test_operator_decide_rejects_replaced_passing_evidence_after_preview(self):
        owner, _, reviewer, identity = self.owner_review_fixture()
        process, master = self.launch_owner_decision(
            owner, dict(identity, outcome='accepted', reason='Synthetic exact review'))
        preview = self.await_owner_decision_prompt(process)
        self.assertIn(b'Check the summary includes every fixture value', preview)
        self.assertIn(b'Initial assertion covers all fixture values', preview)
        self.assertIn(b'Prior owner decision to revisit', preview)
        recorded = reviewer.execute('submit_review', dict(
            identity, check_id='review', outcome='pass', detail='Different passing assertion'))
        os.write(master, b'CONFIRM decide\n')
        result, _ = process.communicate(timeout=15)
        self.assertEqual(process.returncode, 2, result.decode())
        self.assertIn(b'STALE_REVIEW', result)
        self.assertEqual(owner.snapshot()['ledger_head'], recorded['ledger_head'])

    def test_operator_decide_allows_unrelated_task_progress_after_preview(self):
        owner, worker, _, identity = self.owner_review_fixture()
        observed = owner.snapshot()
        expected_evidence_id = observed['tasks'][0]['evidence'][0]['id']
        process, master = self.launch_owner_decision(
            owner, dict(identity, outcome='accepted', reason='Synthetic exact review',
                        expected_review_basis=Engine.review_basis(observed['tasks'][0], observed)))
        self.await_owner_decision_prompt(process)
        worker.execute('claim_task', dict(task_id='other-task', contract_revision=1, lease_seconds=3600))
        os.write(master, b'CONFIRM decide\n')
        result, _ = process.communicate(timeout=15)
        self.assertEqual(process.returncode, 0, result.decode())
        state = json.loads(result)
        self.assertEqual([task['status'] for task in state['tasks']], ['accepted', 'claimed'])
        self.assertEqual(state['tasks'][0]['decisions'][-1]['evidence_ids'], [expected_evidence_id])

    def test_operator_decide_does_not_replace_a_supplied_stale_basis(self):
        owner, _, reviewer, identity = self.owner_review_fixture()
        observed = owner.snapshot()
        expected_basis = Engine.review_basis(observed['tasks'][0], observed)
        recorded = reviewer.execute('submit_review', dict(
            identity, check_id='review', outcome='pass', detail='Different passing assertion'))
        process, _ = self.launch_owner_decision(
            owner, dict(identity, outcome='accepted', reason='Synthetic exact review',
                        expected_review_basis=expected_basis))
        result, _ = process.communicate(timeout=15)
        self.assertEqual(process.returncode, 2, result.decode())
        self.assertIn(b'STALE_REVIEW', result)
        self.assertNotIn(b'CONFIRM decide', result)
        self.assertEqual(owner.snapshot()['ledger_head'], recorded['ledger_head'])
