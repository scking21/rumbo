"""Each check batch decodes its exact artifact once for file_contains checks."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from rumbo.core import Engine


class DecodeCountingBytes(bytes):
    def __new__(cls, value):
        instance = super().__new__(cls, value)
        instance.decode_calls = 0
        return instance

    def decode(self, *args, **kwargs):
        self.decode_calls += 1
        return super().decode(*args, **kwargs)


class FileContainsCacheTests(unittest.TestCase):
    def setup_artifact(self, raw, checks):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        owner = Engine(root, 'owner', 'human', clock=lambda: 1000)
        worker = Engine(root, 'maker', 'worker', clock=lambda: 1000)
        owner.execute('create_contract', dict(
            project_id='cache', goal='Exact checks', original_request='Check all criteria',
            decision_owner='owner', constraints=[],
            tasks=[dict(id='one', title='One', dependencies=[], acceptance=checks)],
        ))
        worker.execute('claim_task', dict(task_id='one', contract_revision=1, lease_seconds=300))
        path = root / 'artifact.bin'
        path.write_bytes(raw)
        worker.execute('submit_artifact', dict(task_id='one', contract_revision=1, path='artifact.bin'))
        return worker, raw

    def run_checks_with_counting_bytes(self, worker, raw):
        counted = DecodeCountingBytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        worker._digest_artifact = lambda artifact: (digest, len(counted), counted)
        state = worker.execute('run_checks', dict(task_id='one', contract_revision=1, artifact_revision=1))
        return state, counted

    def test_repeated_valid_file_contains_checks_decode_once(self):
        checks = [dict(id='first', kind='file_contains', value='needle'),
                  dict(id='second', kind='file_contains', value='haystack'),
                  dict(id='missing', kind='file_contains', value='absent')]
        worker, raw = self.setup_artifact(b'haystack needle', checks)
        state, counted = self.run_checks_with_counting_bytes(worker, raw)
        evidence = state['tasks'][0]['evidence']
        self.assertEqual([item['outcome'] for item in evidence], ['pass', 'pass', 'fail'])
        self.assertEqual(counted.decode_calls, 1)

    def test_repeated_invalid_file_contains_checks_decode_once_and_fail(self):
        checks = [dict(id='first', kind='file_contains', value='needle'),
                  dict(id='second', kind='file_contains', value='replacement'),
                  dict(id='third', kind='file_contains', value='absent')]
        worker, raw = self.setup_artifact(b'valid prefix\xed\xa0\x80suffix', checks)
        state, counted = self.run_checks_with_counting_bytes(worker, raw)
        evidence = state['tasks'][0]['evidence']
        self.assertEqual([item['outcome'] for item in evidence], ['fail', 'fail', 'fail'])
        self.assertEqual(counted.decode_calls, 1)
