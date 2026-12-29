import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOD = 'import unittest\nclass A(unittest.TestCase):\n' + ''.join('    def test_%02d(self): pass\n' % n for n in range(30))


class RunAdapterTests(unittest.TestCase):
    def run_on(self, **files):
        with tempfile.TemporaryDirectory() as folder:
            tests = Path(folder, 'tests')
            tests.mkdir()
            for name, text in files.items():
                (tests / (name + '.py')).write_text(text)
            done = subprocess.run([sys.executable, str(ROOT / 'scripts/run_adapter_tests.py'), '--root', folder, '--jobs', '2'],
                                  capture_output=True, text=True, env=dict(os.environ, MARK=os.path.join(folder, 'mark')))
        return done.returncode, done.stdout + done.stderr

    def test_every_test_runs_and_skips_are_counted(self):
        code, out = self.run_on(test_a=GOOD, test_b='import unittest\nclass B(unittest.TestCase):\n'
                                                    '    @unittest.skip("x")\n    def test_b(self): pass\n')
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r'Ran 31 of 31 tests in \d+ s, 2 at once: 1 skipped, 0 groups failed')

    def test_a_failure_fails_the_run_and_shows_why(self):
        code, out = self.run_on(test_a=GOOD, test_b='import unittest\nclass B(unittest.TestCase):\n'
                                                    '    def test_b(self): self.fail("the reason")\n')
        self.assertEqual(code, 1)
        self.assertIn('FAILED test_b.B', out)
        self.assertIn('the reason', out)

    def test_one_that_passes_alone_is_named(self):
        code, out = self.run_on(test_a='import os, unittest\nclass A(unittest.TestCase):\n    def test_a(self):\n'
                                       '        first = not os.path.exists(os.environ["MARK"])\n'
                                       '        open(os.environ["MARK"], "w").close()\n        self.assertFalse(first)\n')
        self.assertEqual(code, 0, out)
        self.assertIn('PASSED ALONE test_a.A', out)

    def test_a_file_that_cannot_load_or_a_process_that_dies_fails_the_run(self):
        self.assertEqual(self.run_on(test_a=GOOD, test_b='import nothing_here')[0], 1)
        code, out = self.run_on(test_a='import os, unittest\nclass A(unittest.TestCase):\n    def test_a(self): os._exit(0)\n')
        self.assertEqual(code, 1)
        self.assertIn('Not every test ran.', out)
        self.assertEqual(self.run_on()[0], 1)


if __name__ == '__main__':
    unittest.main()
