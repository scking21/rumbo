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
        self.out = done.stdout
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

    def test_later_prompts_name_what_stands_and_show_what_the_message_is_about(self):
        self.save(3)
        self.assertEqual(self.show(), 3)
        self.assertIn("Ask each question once", self.out)
        self.assertEqual(self.show(prompt="What was the way in Decision 2 again?") + self.out.count("still valid: "), 2)
        self.assertIn("Objective: Port it", self.out)
        self.assertNotIn("Ask each question once", self.out)
        self.assertIn("as before, ask the user only", self.out)

    def test_new_and_changed_decisions_are_shown_whole_once(self):
        self.save(3)
        self.show()
        with open(self.record, encoding="utf-8") as handle:
            doc = json.load(handle)
        doc["items"][0]["status"] = "rejected"
        doc["items"].append({"id": "I4", "text": "Ship in May", "quote": "We ship in May, not before.", "status": "commitment"})
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)
        self.show()
        self.assertIn("[rejected] I1 ", self.out)
        self.assertIn("[commitment] I4 Ship in May", self.out)
        self.assertIn('Recorded quote I4: "We ship in May, not before."', self.out)
        self.assertIn("still valid: I2, I3.", self.out)
        self.show()
        self.assertNotIn("Ship in May", self.out)
        self.assertIn("I4", self.out)

    def test_what_did_not_fit_is_never_called_listed(self):
        self.save(400, "x" * 150)
        shown = set()
        for _ in range(6):
            self.show()
            stands = [line for line in self.out.split("\n") if "still valid: " in line]
            named = set(stands[0].split("still valid: ")[1].split(" and ")[0].rstrip(".").split(", ")) if stands else set()
            self.assertLessEqual(named, shown)
            shown |= {line.split()[1] for line in self.out.split("\n") if line.startswith("[commitment] I")}
        self.assertGreater(len(shown), 40)

    def test_the_whole_record_comes_back_after_a_while_and_after_a_compaction(self):
        counts = [self.show() for _ in range(9)]
        self.assertEqual([n for n, count in enumerate(counts) if count == 45], [0, 8])
        self.assertEqual(self.show(source="compact", prompt=None), 45)
        self.assertEqual(self.show(), 0)

    def test_the_marker_holds_no_words(self):
        self.show()
        for name in os.listdir(os.path.join(self.root, "state")):
            if name.endswith(".listed"):
                with open(os.path.join(self.root, "state", name), encoding="utf-8") as handle:
                    self.assertRegex(handle.read(), r"\A\d+(?:\n[0-9a-f]{16})+\Z")
                break
        else:
            self.fail("no marker")


if __name__ == "__main__":
    unittest.main()
