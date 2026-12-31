"""House style said as a fact ("I use plain functions with assert") or as a correction of the agent's work."""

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

EMPTY = {"version": 1, "objective": {"text": "g", "quote": "g"}, "items": [], "checks": []}
FIRST = "Write slug.py with a function slugify(text) that turns a title into a url slug."
CORRECTION = ("Too long, that's way too much explaining. The docstrings are one line in this project. "
              "And no type hints please, they make it hard to read for me.")


def proposed(text):
    return [row["quote"] for row in capture.candidates(text, EMPTY, R)]


class HouseStyleTests(unittest.TestCase):
    def test_the_labelled_sentences(self):
        with open(os.path.join(HERE, "fixtures", "house-style.tsv"), encoding="utf-8") as handle:
            rows = [line.rstrip("\n").split("\t") for line in handle]
        style = [text for label, text in rows if label == "1"]
        others = [text for label, text in rows if label == "0"]
        self.assertGreaterEqual(sum(bool(proposed(text)) for text in style), 31)  # of 55
        self.assertGreaterEqual(sum(bool(proposed(text) or R.MAYBE_SETTLED.search(text) or capture.HABIT.search(text))
                                    for text in style), 50)
        self.assertLessEqual(sum(bool(proposed(text)) for text in others), 6)  # of 59

    def test_a_habit_counts_when_it_answers_the_work(self):
        self.assertEqual(proposed("You used feet, I write in meters and Celsius."), ["You used feet, I write in meters and Celsius."])
        self.assertEqual(proposed("We log in with Google."), [])
        self.assertEqual(capture._unsure("We log in with Google.", EMPTY, R, []), ["We log in with Google."])

    def test_the_correction_reaches_the_record(self):
        with tempfile.TemporaryDirectory() as root:
            root = os.path.realpath(root)
            os.mkdir(os.path.join(root, ".rumbo"))
            transcript = os.path.join(root, "one.jsonl")
            with open(transcript, "w", encoding="utf-8") as handle:
                for text in (FIRST, CORRECTION):
                    handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")

            def run(*args, stdin):
                done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "record.py"), args[0], "--record",
                                       os.path.join(root, ".rumbo", "record.json"), *args[1:]], input=stdin, text=True, cwd=root,
                                      capture_output=True, env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(root, "s"), RUMBO_LOG="0"))
                self.assertEqual(done.returncode, 0, done.stderr)
                return done.stdout
            run("show", stdin=json.dumps({"session_id": "one", "prompt": FIRST}))
            out = run("show", stdin=json.dumps({"session_id": "one", "prompt": CORRECTION}))
            self.assertIn('"The docstrings are one line in this project."', out)
            self.assertIn('"And no type hints please, they make it hard to read for me."', out)
            # The agent hands back one of the two as the goal: that one becomes an item, the other is proposed.
            out = run("init", "--transcript", transcript, "--objective", "Small tools", "--quote", "-",
                      stdin="And no type hints please, they make it hard to read for me.\n")
            self.assertIn("[commitment] And no type hints please", out)
            self.assertIn('"The docstrings are one line in this project."', out)


if __name__ == "__main__":
    unittest.main()
