"""A session that settles things without planning words is told to start a record at the third decision."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
FIRST = "Write trails.py with a function that reads a CSV. Standard library only."
SECOND = "Now add a sort. And the CSV stays as it is, we never write to it."
THIRD = "Miles are out."
EARLY = "The user just wrote: "


class StartNudgeTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")

    def prompt(self, text, session="s1"):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), "show", "--record", self.record],
                              input=json.dumps({"session_id": session, "prompt": text}), text=True, capture_output=True,
                              cwd=self.root, env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def test_a_decision_asks_at_once_and_the_third_insists(self):
        out = self.prompt(FIRST)
        self.assertIn(EARLY + '"Standard library only."', out)
        self.assertIn("If it is only about this step, go on without one", out)
        self.assertEqual(self.prompt(SECOND), "")
        out = self.prompt(THIRD)
        self.assertIn("The user has settled 3 things in this session", out)
        self.assertIn('just now: "Miles are out."', out)
        self.assertIn("init --record", out)
        self.assertEqual(self.prompt("No Docker."), "")

    def test_a_word_that_rules_often_have_is_enough_to_ask(self):
        for n, (text, quoted) in enumerate((
                ("I edit that file by hand too, so it has to stay readable. Add a done command.", "so it has to stay readable."),
                ("My Mac's bash is ancient, so stick to what that can do.", "stick to what that can do."),
                ("Comments in Dutch please.", "Comments in Dutch please."))):
            with self.subTest(text=text):
                out = self.prompt(text, "early%d" % n)
                self.assertIn(EARLY, out)
                self.assertIn(quoted, out)
                self.assertNotIn("Add a done command", out)
        self.assertEqual(self.prompt("Why does it never print anything?", "q"), "")

    def test_each_session_counts_for_itself(self):
        for session, text in (("a", FIRST), ("b", SECOND), ("c", THIRD)):
            self.assertIn(EARLY, self.prompt(text, session))
        self.assertEqual(self.prompt(SECOND, "a"), "")
        self.assertIn("settled 3 things", self.prompt(THIRD, "a"))
        self.assertEqual(self.prompt(THIRD, None), "")

    def test_the_fourth_message_asks_to_look_back_once(self):
        for text in ("Fix the crash in the parser.", "/compact", "Why does it fail?", "The chart looks good."):
            self.assertEqual(self.prompt(text), "", text)
        out = self.prompt("Run the tests again.")
        self.assertIn("This is message 4 of this session. Look back over what the user wrote", out)
        self.assertIn("If there is none, go on without one", out)
        for text in ("Thanks, that works.", "Now explain the second function.", "Standard library only."):
            self.assertEqual(self.prompt(text), "", text)

    def test_a_long_decision_is_cut_and_the_marker_holds_only_a_number(self):
        out = self.prompt("Never use %s. No Docker. Miles are out." % ("a very old library " * 12).strip())
        self.assertIn("\\u2026", out.encode("unicode_escape").decode())
        state = os.path.join(self.root, "state")
        name, = [name for name in os.listdir(state) if name.endswith(".said")]
        with open(os.path.join(state, name), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "3 1 1")


if __name__ == "__main__":
    unittest.main()
