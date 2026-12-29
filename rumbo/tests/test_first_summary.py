"""A context starts with the whole record; later prompts get the short summary."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
CAP = 10000  # Claude Code moves a longer hook output into a file


class FirstSummaryTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, "record.json")
        self.save(45)

    def save(self, count, words="about the way that part of the app is built"):
        items = [{"id": "I%d" % n, "text": "Decision %d %s" % (n, words), "quote": "Decision %d %s." % (n, words),
                  "status": "commitment"} for n in range(1, count + 1)]
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Port it", "quote": "Port it"}, "items": items, "checks": []}, handle)

    def show(self, *args, session="s1", state="state", **more):
        payload = dict({"session_id": session, "prompt": "Go on."}, **more)
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), "show", "--record", self.record, *args],
                              input=json.dumps(payload), text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, state), RUMBO_LOG="0"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertLess(len(done.stdout), CAP)
        return sum(line.startswith("[commitment] I") for line in done.stdout.split("\n"))

    def test_the_first_prompt_shows_all_and_the_next_the_short_one(self):
        self.assertEqual(self.show(), 45)
        self.assertLess(self.show(), 30)
        self.assertEqual(self.show(session="s2"), 45)

    def test_all_again_after_a_compaction(self):
        self.show()
        self.assertEqual(self.show(source="compact", prompt=None), 45)
        self.assertLess(self.show(), 30)

    def test_a_given_length_and_a_run_without_a_session_keep_the_short_one(self):
        self.assertLess(self.show("--max-chars", "1400"), 30)
        self.assertLess(self.show(session=None), 30)

    def test_a_state_directory_that_cannot_be_written_does_not_repeat_it_all(self):
        with open(os.path.join(self.root, "file"), "w", encoding="utf-8"):
            pass
        self.assertLess(self.show(state="file"), 30)

    def test_a_very_long_record_stays_under_what_claude_code_keeps(self):
        self.save(400, "x" * 150)
        self.assertGreater(self.show(), 20)


if __name__ == "__main__":
    unittest.main()
