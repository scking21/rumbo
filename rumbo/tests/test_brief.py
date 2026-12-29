"""A subagent starts with the user's decisions, which its own conversation does not have."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import brief  # noqa: E402
import record  # noqa: E402


def item(key, text, status="commitment", quote=None, **more):
    return dict({"id": key, "text": text, "quote": quote or text + ".", "status": status}, **more)


ITEMS = [item("I1", "Storage is Postgres", quote="Use Postgres."), item("I2", "No Redis", "rejected", never=["redis"]),
         item("I3", "Dark mode", "exploring", "Maybe a dark mode later."), item("I4", "Old plan"),
         item("I5", "New plan", replaces=["I4"]), item("I6", "Set up the repo", "done"),
         item("I7", "Launch", "deferred", due="2027-01-04")]


class BriefTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")

    def save(self, items, raw=None):
        os.makedirs(os.path.dirname(self.record), exist_ok=True)
        with open(self.record, "w", encoding="utf-8") as handle:
            handle.write(raw if raw is not None else json.dumps(
                {"version": 1, "objective": {"text": "Port it", "quote": "Port it"}, "items": items, "checks": []}))

    def hook(self):
        done = subprocess.run([os.path.join(ROOT, "scripts", "subagent.sh")], text=True, capture_output=True, cwd=self.root,
                              input=json.dumps({"session_id": "s1", "hook_event_name": "SubagentStart", "agent_id": "a1",
                                                "agent_type": "Explore"}),
                              env=dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_PROJECT_DIR=self.root,
                                       RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        if not done.stdout:
            return None
        output = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(sorted(output), ["additionalContext", "hookEventName"])
        self.assertEqual(output["hookEventName"], "SubagentStart")
        return output["additionalContext"]

    def test_the_hook_is_registered_for_every_kind_of_subagent(self):
        with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as handle:
            entry, = json.load(handle)["hooks"]["SubagentStart"]
        self.assertNotIn("matcher", entry)
        self.assertEqual(entry["hooks"][0]["command"], '"${CLAUDE_PLUGIN_ROOT}"/scripts/subagent.sh')
        self.assertTrue(os.access(os.path.join(ROOT, "scripts", "subagent.sh"), os.X_OK))

    def test_it_gets_what_stands_and_what_is_open(self):
        self.save(ITEMS)
        self.assertEqual(self.hook().split("\n")[1:-2], [
            "Objective: Port it", "Ruled out by the user:", '- I2 No Redis (never write: "redis")', "Decided by the user:",
            '- I1 Storage is Postgres (the user: "Use Postgres.")', "- I5 New plan",
            "Not decided yet (do not settle these; say in your answer what they depend on):",
            '- I3 Dark mode (the user: "Maybe a dark mode later.")', "- I7 Launch [deferred] (until 2027-01-04)"])

    def test_it_leaves_no_trace_and_asks_nothing_of_the_user(self):
        self.save(ITEMS)
        text = self.hook()
        self.assertFalse(os.path.exists(os.path.join(self.root, "state")) and
                         [name for name in os.listdir(os.path.join(self.root, "state")) if name.startswith("s1")])
        self.assertEqual(os.listdir(os.path.dirname(self.record)), ["record.json"])
        for words in ("ask the user", "Record the ones", " add --record"):
            self.assertNotIn(words, text)

    def test_nothing_without_decisions_or_with_a_broken_record(self):
        self.assertIsNone(self.hook())
        self.save([])
        self.assertIsNone(self.hook())
        self.save([item("I1", "Set up", "done")])
        self.assertIsNone(self.hook())
        self.save([], raw="{broken")
        self.assertIsNone(self.hook())

    def test_a_long_record_keeps_the_rulings_and_names_the_rest(self):
        items = [item("C%d" % n, "Decision %d about the way that part of the app is built and shipped" % n) for n in range(60)] + \
                [item("R%d" % n, "No tool number %d" % n, "rejected") for n in range(5)]
        data = {"objective": {"text": "g" * 900, "quote": "g"}, "items": items}
        text = brief.text(data, "/p/.rumbo/record.json", record)
        self.assertLessEqual(len(text), brief.MAX_CHARS + 60)
        for n in range(5):
            self.assertIn("- R%d No tool" % n, text)
        self.assertIn("- C59 ", text)
        self.assertNotIn("- C0 ", text)
        self.assertRegex(text, r'Not shown here: \d+ more, such as C\d+.*lookup --record "/p/.rumbo/record.json" --item ID')


if __name__ == "__main__":
    unittest.main()
