"""A sentence that turns around a decision of the record names it, also one that was ruled out or put off."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
import capture  # noqa: E402
import record  # noqa: E402
import reversal  # noqa: E402


def rows():
    with open(os.path.join(HERE, "fixtures", "reversals.tsv"), encoding="utf-8") as handle:
        return [line.rstrip("\n").split("\t") for line in handle if line.strip() and not line.startswith("#")]


def item(number, quote, status="commitment", **more):
    return dict({"id": "I%d" % number, "text": quote.rstrip("."), "quote": quote, "status": status}, **more)


def book(*items):
    return {"version": 1, "objective": {"text": "g", "quote": "g"}, "items": list(items), "checks": []}


def named(sentence, *items):
    return [changed for row in capture.candidates(sentence, book(*items), record) for changed in row.get("changes") or []]


class ReversalTests(unittest.TestCase):
    def test_the_labelled_pairs(self):
        # "m" and "f" name what is still wrong; a change that puts one right should relabel it.
        for quote, status, sentence, label in rows():
            with self.subTest(old=quote, new=sentence):
                hit = "I1" in named(sentence, item(1, quote, status), item(2, "Keep the header blue."))
                self.assertEqual(hit, label in "1f")

    def test_only_items_that_still_stand(self):
        old = item(1, "Never use Redis.", "rejected")
        self.assertEqual(named("Let's use Redis after all.", old), ["I1"])
        self.assertEqual(named("Let's use Redis after all.", dict(old, status="done")), [])
        self.assertEqual(named("Let's use Redis after all.", old, item(2, "Use Kafka.", replaces=["I1"])), [])

    def test_a_sentence_without_a_cue_counts_only_with_its_item(self):
        self.assertEqual(capture.candidates("Emojis are fine in the README.", book(), record), [])
        self.assertEqual(named("Emojis are fine in the README.", item(1, "No emojis in the README.", "rejected")), ["I1"])
        for sentence in ("The emojis in the README are broken.", "Are emojis fine in the README?"):
            with self.subTest(sentence=sentence):
                self.assertEqual(named(sentence, item(1, "No emojis in the README.", "rejected")), [])

    def test_the_prompt_hook_names_it_and_add_says_what_to_do(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "record.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(book(item(1, "Never use Redis.", "rejected")), handle)
            env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(root, "state"), RUMBO_LOG="0")

            def run(*args, stdin=""):
                return subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), args[0], "--record", path, *args[1:]],
                                      input=stdin, text=True, capture_output=True, env=env, cwd=root).stdout
            shown = run("show", stdin=json.dumps({"session_id": "s1", "prompt": "Let's use Redis after all."}))
            self.assertIn('"Let\'s use Redis after all." (may change I1)', shown)
            self.assertIn("it may change I1", run("add", "--from", "P1"))

    def test_many_items_stay_quick(self):
        items = [item(n, "Never use part%d of the old module for the queue." % n, "rejected") for n in range(200)]
        start = time.perf_counter()
        self.assertEqual(reversal.about("Use part7 of the old module for the queue.", items), ["I7"])
        self.assertLess(time.perf_counter() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
