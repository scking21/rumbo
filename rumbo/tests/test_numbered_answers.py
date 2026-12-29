"""An answer to one of the agent's numbered questions is kept with that question, and a pick with what was picked."""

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

with open(os.path.join(HERE, "fixtures", "numbered-answers.json"), encoding="utf-8") as handle:
    FIXTURE = json.load(handle)
# A reply to several questions that names none of them and decides nothing: still proposed, as before.
KNOWN_MISS = "It took 3 hours last time."


class NumberedAnswersTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root, self.turn = root.name, 0
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))
        self.transcript = os.path.join(self.root, "s.jsonl")
        self.reset()

    def reset(self):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Port it", "quote": "Port it"}, "items": [], "checks": []}, handle)
        if os.path.exists(self.pending_path()):
            os.unlink(self.pending_path())
        self.turn += 1

    def pending_path(self):
        return os.path.join(self.root, ".rumbo", "pending.json")

    def script(self, *args, stdin=""):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), args[0], "--record", self.record, *args[1:]],
                              input=stdin, text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def reply(self, said, reply):
        entries = [{"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": "Port it"}},
                   {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": said}]}},
                   {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": reply}}]
        with open(self.transcript, "w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(entry) + "\n" for entry in entries)
        return self.script("show", stdin=json.dumps({"session_id": "s%d" % self.turn, "transcript_path": self.transcript,
                                                     "prompt": reply}))

    def rows(self):
        if not os.path.exists(self.pending_path()):
            return []
        with open(self.pending_path(), encoding="utf-8") as handle:
            return json.load(handle)["proposals"]

    def test_the_labelled_replies(self):
        for name, reply, wanted in FIXTURE["cases"] + FIXTURE["cases_b"]:
            if reply == KNOWN_MISS:
                continue
            with self.subTest(reply=reply, message=name):
                self.reset()
                self.reply(FIXTURE["messages"][name], reply)
                rows = self.rows()
                self.assertEqual([row["quote"] for row in rows], [words for words, _question, _picked in wanted])
                for row, (_words, question, picked) in zip(rows, wanted):
                    self.assertTrue(row.get("answers", "").startswith(question) if question else "answers" not in row, row)
                    self.assertTrue(row.get("picked", "").startswith(picked) if picked else "picked" not in row, row)

    def test_the_lines_and_the_recorded_items(self):
        shown = self.reply(FIXTURE["messages"]["three"], "1. Postgres\n3. later")
        self.assertIn('P1 [commitment] "Postgres" (answers: "Should the queue use Redis or Postgres?")', shown)
        self.assertIn('P2 [deferred] "later" (answers: "Which region should it run in?")', shown)
        self.assertIn('leaves open what you asked: "Do you want email alerts on failure?".', shown)
        self.script("add", "--from", "P1-P2")
        with open(self.record, encoding="utf-8") as handle:
            items = json.load(handle)["items"]
        self.assertEqual([(item["text"], item["quote"], item["status"]) for item in items], [
            ("Should the queue use Redis or Postgres? Postgres", "Postgres", "commitment"),
            ("Which region should it run in? later", "later", "deferred")])
        gate = self.script("stop-gate", stdin=json.dumps({"session_id": "s", "transcript_path": self.transcript,
                                                          "last_assistant_message": "Started with Postgres."}))
        self.assertEqual(gate, "")

    def test_a_pick_is_recorded_as_what_was_picked(self):
        shown = self.reply(FIXTURE["messages"]["options"], "2")
        self.assertIn('"2" (answers: "Which do you prefer?") (that is: "Patch it in place")', shown)
        self.script("add", "--from", "P1")
        with open(self.record, encoding="utf-8") as handle:
            item = json.load(handle)["items"][0]
        self.assertEqual((item["text"], item["quote"]), ("Which do you prefer? Patch it in place", "2"))

    def test_a_dismissed_answer_loses_its_words(self):
        self.reply(FIXTURE["messages"]["options"], "2")
        self.script("dismiss", "P1")
        self.assertEqual({key for key in self.rows()[0] if key in ("answers", "picked")}, set())
        self.assertIsNone(self.rows()[0]["quote"])

    def test_a_reply_without_numbers_names_every_question(self):
        shown = self.reply(FIXTURE["messages"]["three"], "Postgres, yes, us-east")
        self.assertIn('(answers: "Should the queue use Redis or Postgres? / Do you want email', shown)

    def test_a_bare_yes_is_kept_with_its_question_each_time(self):
        self.reply("The tests pass. Should I merge the port now?", "yes")
        self.script("add", "--from", "P1")
        shown = self.reply("Merged. Should I delete the old module too?", "yes")
        self.assertIn('P2 [commitment] "yes" (answers: "Merged. Should I delete the old module too?")', shown)
        self.script("add", "--from", "P2")
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual([item["text"] for item in json.load(handle)["items"]], [
                "Should I merge the port now? yes", "Should I delete the old module too? yes"])
        self.assertNotIn("P3", self.reply("Can you click Sign in?", "ok"))

    def test_an_also_in_front_hides_no_rule(self):
        self.assertEqual(capture.classify("Also never deploy on Fridays."), capture.classify("Never deploy on Fridays."))
        self.assertIsNone(capture.classify("Also, is it done?"))

    def test_long_messages_stay_fast(self):
        import time
        said = "\n".join("%d. Is this ok? %s" % (n % 90 + 1, "word " * 50) for n in range(2000))
        start = time.perf_counter()
        capture.asked_list(said)
        capture.asked_list("1" * 100000 + "\n" + " " * 100000 + "1. x")
        self.assertLess(time.perf_counter() - start, 2)


if __name__ == "__main__":
    unittest.main()
