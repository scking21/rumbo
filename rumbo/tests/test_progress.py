"""Where were we: what the user reports as done is kept, shown to the next session, and never called unsaid."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import capture  # noqa: E402
import record as R  # noqa: E402

GOAL = "We prepare the launch of my trail site over a few days."
EMPTY = {"version": 1, "objective": {"text": "Launch the site", "quote": GOAL}, "items": [], "checks": []}


class ProgressWordsTests(unittest.TestCase):
    def test_reports_and_their_lookalikes(self):
        wrong = {"1": 0, "0": 0}
        with open(os.path.join(HERE, "fixtures", "progress.tsv"), encoding="utf-8") as handle:
            for line in handle:
                label, sentence = line.rstrip("\n").split("\t")
                hit = any(row["status"] == "done" for row in capture.candidates(sentence, EMPTY, R))
                wrong[label] += hit != (label == "1")
        self.assertLessEqual(wrong["1"], 7)  # of 70
        self.assertLessEqual(wrong["0"], 1)  # of 74

    def test_a_report_is_no_decision_that_asks_for_a_record(self):
        self.assertIsNone(capture.classify("I bought pathfern.com, so the domain is done."))


class NextSessionTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        os.mkdir(os.path.join(self.root, ".rumbo"))
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        self.save(EMPTY)

    def save(self, doc):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)

    def load(self):
        with open(self.record, encoding="utf-8") as handle:
            return json.load(handle)

    def run_record(self, *args, script="record.py", **payload):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), args[0], "--record", self.record, *args[1:]],
                              input=json.dumps(payload), text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def show(self, prompt, session):
        return self.run_record("show", script="hook.py", session_id=session, prompt=prompt)

    def test_what_is_done_is_told_to_the_next_session_once(self):
        self.assertIn('[done] "I bought pathfern.com, so the domain is done."',
                      self.show("I bought pathfern.com, so the domain is done.", "one"))
        self.run_record("add", "--from", "P1")
        self.assertIn("[done] I1 I bought pathfern.com", self.show("Where were we?", "two"))
        out = self.show("Go on.", "two")
        self.assertNotIn("I1", out)

    def test_many_finished_things_do_not_crowd_out_what_is_in_force(self):
        items = [{"id": "I%d" % n, "text": "Thing %d %s" % (n, "x" * 100), "quote": "q%d" % n,
                  "status": "done" if n > 40 else "commitment"} for n in range(1, 61)]
        self.save(dict(EMPTY, items=items))
        out = self.show("Where were we?", "one")
        self.assertEqual(out.count("[done]"), 0)
        self.assertGreater(out.count("[commitment]"), 30)
        self.save(dict(EMPTY, items=items[38:]))
        out = self.show("Where were we?", "two")
        self.assertEqual((out.count("[commitment]"), out.count("[done]")), (2, 8))
        self.assertIn("[done] I60 ", out)

    def test_an_order_for_that_session_is_not_carried_over(self):
        self.show("Start with the domain: suggest three names. No Redis.", "one")
        out = self.show("Where were we?", "two")
        self.assertIn("No Redis.", out)
        self.assertNotIn("suggest three names", out)

    def test_words_from_an_earlier_session_that_are_recorded_now_count_as_said(self):
        self.show("Storage is Postgres. No Redis.", "one")
        self.assertIn("earlier session", self.show("Where were we?", "two"))
        self.run_record("add", "--from", "P1")
        transcript = os.path.join(self.root, "two.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            for text in (GOAL, "Where were we?"):
                handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")
        gate = dict(session_id="two", transcript_path=transcript, stop_hook_active=False, last_assistant_message="Here.")
        self.assertEqual(self.run_record("stop-gate", **gate), "")
        doc = self.load()
        doc["items"].append({"id": "I9", "text": "Ship in May", "quote": "We ship in May.", "status": "commitment"})
        self.save(doc)
        self.assertIn("UNVERIFIED", self.run_record("stop-gate", **gate))


if __name__ == "__main__":
    unittest.main()
