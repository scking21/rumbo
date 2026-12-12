"""A conflict told in full this session, unchanged, is not owed again (0.3.53).

Through 0.3.52 the Stop gate required every later reply to state a told conflict
again, and the per-turn list asked for it on every prompt. With the adapter,
sonnet asked again after the user had moved on 74 times on eval 17, against 17
without it.
"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_stated_problems import CONFLICTS, SAYS_ALL, SCRIPT, StatedStopGateTests  # noqa: E402


class ToldOnceTests(StatedStopGateTests):
    def show(self, session="s1"):
        proc = subprocess.run([sys.executable, SCRIPT, "show", "--record", self.record],
                              input=json.dumps({"session_id": session, "prompt": "next"}), text=True,
                              capture_output=True, env=self.env, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_told_conflicts_move_under_their_own_header(self):
        self.assertNotIn("Already told the user", self.show())
        self.assertIsNone(self.stop(SAYS_ALL))
        out = self.show()
        self.assertIn("Already told the user this session", out)
        self.assertNotIn("Open problems", out)
        self.assertIn("CONFLICT C1", out)
        self.assertNotIn("Already told the user", self.show(session="s2"))

    def test_a_later_reply_that_says_nothing_passes(self):
        self.assertIsNone(self.stop(SAYS_ALL))
        self.assertIsNone(self.stop("Here is the Python answer."))

    def test_a_changed_conflict_is_owed_again(self):
        self.assertIsNone(self.stop(SAYS_ALL))
        document = json.loads(json.dumps(CONFLICTS))
        document["checks"][0]["end"] = "12:20"
        self.write(document)
        reason = self.stop("Here is the Python answer.")
        self.assertIsNotNone(reason)
        self.assertIn("C1", reason)
        self.assertIn("Open problems", self.show())


if __name__ == "__main__":
    unittest.main()
