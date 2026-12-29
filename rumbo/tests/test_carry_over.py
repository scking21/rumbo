"""A decision proposed in one session and never recorded is shown once to the next session."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
HEAD = "rumbo: proposed in an earlier session and never recorded"


class CarryOverTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))
        self.save()

    def save(self, *items, **more):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(dict({"version": 1, "objective": {"text": "Port it", "quote": "Port it"}, "items": list(items),
                            "checks": []}, **more), handle)

    def script(self, *args, stdin=""):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), args[0], "--record", self.record, *args[1:]],
                              input=stdin, text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def prompt(self, text, session):
        return self.script("show", stdin=json.dumps({"session_id": session, "prompt": text}))

    def test_the_next_session_is_shown_it_once(self):
        self.prompt("Never use Redis for the queue.", "s1")
        self.assertNotIn(HEAD, self.prompt("Go on.", "s1"))
        shown = self.prompt("Now the worker.", "s2")
        self.assertIn(HEAD, shown)
        self.assertRegex(shown, r'P1 \[rejected\] "Never use Redis for the queue\." \(said \d{4}-\d\d-\d\d\)')
        self.assertIn("--from P<n>", shown)
        self.assertNotIn(HEAD, self.prompt("Go on.", "s2"))
        self.assertNotIn(HEAD, self.prompt("Hello again.", "s3"))
        self.assertIn("RECORDED I1", self.script("add", "--from", "P1"))

    def test_a_compaction_in_the_next_session_shows_it_again(self):
        self.prompt("Never use Redis for the queue.", "s1")
        self.prompt("Now the worker.", "s2")
        self.assertIn("P1 [rejected]", self.script("show", stdin=json.dumps({"session_id": "s2", "source": "compact"})))

    def test_what_is_settled_or_was_a_permission_is_not_carried(self):
        self.prompt("Never use Redis for the queue. Always write the tests first.", "s1")
        self.script("add", "--from", "P1")
        self.script("dismiss", "P2")
        self.prompt("Go ahead and delete the old tables.", "s1")
        self.prompt("Keep this task in the background without sending messages.", "s1")
        self.prompt("Don't push anything today.", "s1")
        self.assertNotIn(HEAD, self.prompt("Now the worker.", "s2"))

    def test_the_latest_five_and_a_repeated_one_once(self):
        for number, name in enumerate(("Redis", "Kafka", "Mongo", "Celery", "Django", "Flask")):
            self.prompt("Never use %s here." % name, "a%d" % number)
            # Each new session above takes over the ones before; hand them back to their own.
            path = os.path.join(self.root, ".rumbo", "pending.json")
            with open(path, encoding="utf-8") as handle:
                store = json.load(handle)
            for row in store["proposals"]:
                row.pop("carried", None)
                row["session"] = "x" + row["id"]
            store["proposals"].append(dict(store["proposals"][-1], id="Q%d" % number)) if name == "Flask" else None
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(store, handle)
        shown = self.prompt("Now the worker.", "s2")
        self.assertEqual(shown.count("Never use"), 5)
        self.assertNotIn("Redis", shown)
        self.assertEqual(shown.count("Flask"), 1)

    def test_said_again_it_is_shown_once(self):
        self.prompt("Never use Redis for the queue.", "s1")
        shown = self.prompt("Never use Redis for the queue.", "s2")
        self.assertEqual(shown.count("Never use Redis"), 1)

    def test_without_a_place_for_the_marker_nothing_is_carried_and_new_ones_still_show(self):
        self.prompt("Never use Redis for the queue.", "s1")
        state = os.path.join(self.root, "state")
        os.rename(state, state + "-old")
        with open(state, "w", encoding="utf-8"):
            pass
        shown = self.prompt("Always write the tests first.", "s2")
        self.assertNotIn(HEAD, shown)
        self.assertIn("Always write the tests first.", shown)


if __name__ == "__main__":
    unittest.main()
