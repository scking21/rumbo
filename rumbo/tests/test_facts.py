"""Facts the work rests on: asked about at once, kept one by one, and corrected in every file when one changes."""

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
import reversal  # noqa: E402
import stale  # noqa: E402

FIRST = ("We're writing the material for my club's spring weekend. The weekend is 17 and 18 April, the fee is 45 dollars, "
         "and we meet at the north trailhead. Write invite.md.")
FACTS = "The weekend is 17 and 18 April, the fee is 45 dollars, and we meet at the north trailhead."
CHANGE = "Write mail.txt. Oh, and we meet at the south trailhead, the north lot is closed. The fee drops to 40."


def document(facts):
    return {"version": 1, "objective": {"text": "g", "quote": "g"}, "checks": [],
            "items": [{"id": "I%d" % n, "text": fact, "quote": fact, "status": "commitment"} for n, fact in enumerate(facts, 1)]}


class ChangedFactTests(unittest.TestCase):
    def test_a_new_value_names_the_fact_it_changes(self):
        with open(os.path.join(HERE, "fixtures", "facts.json"), encoding="utf-8") as handle:
            groups = json.load(handle)
        wrong = 0
        for group in groups:
            record = document(group["facts"])

            def hits(sentence):
                return [item for row in capture.candidates(sentence, record, R) for item in row.get("changes") or []]
            for sentence, item in group["changes"]:
                with self.subTest(sentence=sentence):
                    self.assertIn(item, hits(sentence))
            wrong += sum(bool(hits(sentence)) for sentence in group["others"])
        self.assertLessEqual(wrong, 3)  # of 41

    def test_what_counts_as_a_fact(self):
        for sentence in (FACTS, "It listens on port 8080.", "We use Python 3.11 on the server.", "The logs go to /var/log/trail."):
            self.assertTrue(R.FACTS.search(sentence), sentence)
        for sentence in ("The function takes 300 ms.", "The crash is in /src/app/main.py line 3.", "The file has 200 lines.",
                         "Write a mail to 45 people.", "The build takes 20 minutes."):
            self.assertFalse(R.FACTS.search(sentence), sentence)

    def test_the_parts_of_a_sentence(self):
        self.assertEqual(len(capture._fact_parts(FACTS, R)), 3)
        for whole in ("The fee is 45 dollars, 30 for students, and free for children.", "Never push on Friday, and ask first."):
            self.assertEqual(capture._fact_parts(whole, R), [whole])


    def test_a_line_cut_out_of_a_sentence_gets_the_users_spelling(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "t.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": FIRST}}) + "\n")

            def picked(quote):
                record = capture.picked_lines(dict(document([]), objective={"text": "g", "quote": quote}), path, R)
                return record and [item["quote"] for item in record["items"]]
            self.assertEqual(picked("The weekend is 17 and 18 April.\nThe fee is 45 dollars.\nWe meet at the north trailhead."),
                             ["The weekend is 17 and 18 April", "the fee is 45 dollars", "we meet at the north trailhead"])
            self.assertIsNone(picked("The fee is 45 dollars.\nThe fee is 50 dollars."))


class FilesTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = os.path.realpath(root.name)
        os.mkdir(os.path.join(self.root, ".rumbo"))
        self.record = os.path.join(self.root, ".rumbo", "record.json")

    def write(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def run_record(self, *args, stdin=""):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "record.py"), args[0], "--record", self.record, *args[1:]],
                              input=stdin, text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, ".state"), RUMBO_LOG="0"))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_from_the_first_message_to_the_corrected_files(self):
        out = self.run_record("show", stdin=json.dumps({"session_id": "one", "prompt": FIRST}))
        self.assertIn("facts that this work rests on: %s" % json.dumps(FACTS), out)
        transcript = os.path.join(self.root, ".one.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": FIRST}}) + "\n")
        self.run_record("init", "--transcript", transcript, "--objective", "Spring weekend", "--quote", "-", stdin=FACTS + "\n")
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual([item["quote"] for item in json.load(handle)["items"]],
                             ["The weekend is 17 and 18 April", "the fee is 45 dollars", "we meet at the north trailhead."])
        self.write("invite.md", "# Invite\n\nFee: $45\nMeet at the north trailhead.\n")
        self.write("docs/faq.md", "The fee is $45 per person.\n")
        self.write("done.md", "The fee was 45 dollars and is now 40.\nThe north lot is closed.\nRoom 45\n")
        self.write("node_modules/x.md", "fee $45\n")
        out = self.run_record("show", stdin=json.dumps({"session_id": "two", "prompt": CHANGE}))
        self.assertIn("(may change I3)", out)
        self.assertIn("(may change I2)", out)
        out = self.run_record("add", "--from", "P1", "--text", "Meet at the south trailhead (replaces I3: north trailhead)")
        self.assertIn("RECORDED I4 [commitment] Meet at the south trailhead replaces I3", out)
        self.assertIn("still have the old one: invite.md (line 4). Bring them in line", out)
        out = self.run_record("add", "--from", "P2", "--replaces", "I2", "--text", "The fee is 40 dollars")
        self.assertIn("still have the old one: invite.md (line 3), docs/faq.md (line 1).", out)

    def prompt(self, text, session="one", transcript=None):
        return self.run_record("show", stdin=json.dumps({"session_id": session, "prompt": text, "transcript_path": transcript}))

    def test_facts_are_asked_about_once_more_when_no_record_came_of_it(self):
        transcript = os.path.join(self.root, ".one.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": "It listens on port 8080."}}) + "\n")
        self.assertIn("in a call of its own", self.prompt("It listens on port 8080.", transcript=transcript))
        out = self.prompt("Write a README.", transcript=transcript)
        self.assertIn('still no record of the facts that the user gave earlier in this session: "It listens on port 8080."', out)
        self.assertEqual(self.prompt("Add a title.", transcript=transcript), "")
        self.assertIn("Look back over", self.prompt("Add a footer.", transcript=transcript))
        self.prompt("It listens on port 8080.", "two")
        self.assertEqual(self.prompt("Write a README.", "two"), "")  # no transcript, nothing to name

    def test_a_change_without_a_record_points_at_the_files(self):
        self.assertIn("this reads like a change", self.prompt("The server listens on port 9000 now."))
        self.assertNotIn("this reads like a change", self.prompt("The server listens on port 9000.", "two"))

    def test_ports_folders_and_names(self):
        self.write("server.py", "PORT = 8080\nROOT = '/srv/photos'\nOTHER = '/srv/photos-old'\n")
        self.write("README.md", "Open http://localhost:8080 in the browser.\nPort 9000 (8080 is taken)\nBuilt with Postgres.\n")
        self.assertEqual(stale.lines(self.record, "It listens on port 8080 and the photos live in /srv/photos",
                                     "The photos moved to /data/photos, and the server listens on port 9000 now because 8080 is taken.",
                                     reversal), [("README.md", [1]), ("server.py", [1, 2])])
        self.assertEqual(stale.lines(self.record, "Storage is Postgres", "Storage is SQLite", reversal), [("README.md", [3])])
        self.assertIsNone(stale.note(self.record, "The talk is on Monday", "The talk is on Friday", reversal))

    def test_links_and_binary_files_are_not_read(self):
        os.symlink("/etc", os.path.join(self.root, "etc"))
        self.write("real.md", "fee $45\n")
        os.symlink(os.path.join(self.root, "real.md"), os.path.join(self.root, "link.md"))
        with open(os.path.join(self.root, "a.bin"), "wb") as handle:
            handle.write(b"fee $45\0")
        self.assertEqual(stale.lines(self.record, "the fee is 45 dollars", "The fee is 40 dollars", reversal), [("real.md", [1])])


if __name__ == "__main__":
    unittest.main()
