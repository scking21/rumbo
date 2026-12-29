"""The prompt hook names what the agent's last answer used although the user ruled it out."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
HEAD = "rumbo: your last answer used what the user ruled out:"
DASH = "\u2014"
# (the user's rule, the text it rules out, the answer, whether the answer breaks the rule)
CASES = (
    ("No em dashes in prose you write for me.", DASH, "It works %s all tests pass." % DASH, True),
    ("No em dashes.", DASH, "It works%sall tests pass." % DASH, True),
    ("Never use em dashes in replies or commits.", DASH, "Done %s pushed." % DASH, True),
    ("Don't say \"honestly\".", "honestly", "Honestly, the parser is fine.", True),
    ("Never call it a bug fix, those words annoy me.", "bug fix", "This bug\nfix is ready.", True),
    ("Avoid the phrase \"deep dive\".", "deep dive", "I did a deep dive into the logs.", True),
    ("No exclamation marks in your answers.", "!", "All green!", True),
    ("No em dashes in commit messages.", DASH, "It works %s all tests pass." % DASH, False),
    ("No em dashes in the README.", DASH, "It works %s all tests pass." % DASH, False),
    ("Never use --force.", "--force", "I pushed without --force.", False),
    ("Never add \"Generated with\" lines.", "Generated with", "There is no Generated with line.", False),
    ("No em dashes.", DASH, "I replaced `%s` with a comma." % DASH, False),
    ("No em dashes.", DASH, "The line was:\n> It works %s mostly\nand is gone." % DASH, False),
    ("No em dashes.", DASH, "```\na %s b\n```\nThat is the output." % DASH, False),
    ("Don't say \"honestly\".", "honestly", "I took out \"honestly\" as you asked.", False),
    ("Never write \"seamless\" in anything for me.", "seamless", "A seamless setup.", True),
    ("Never start with \"Great question\".", "Great question", "Great question. The cache is stale.", True),
    ("Don't use emojis.", "\u2705", "\u2705 All done.", True),
    ("No semicolons in the TypeScript.", ";", "It works; ship it.", False),
    ("No em dashes in the abstract.", DASH, "Shorter now %s 180 words." % DASH, False),
    ("Never write raw SQL.", "raw SQL", "The raw SQL is gone.", False),
    ("Never call the billing API.", "billing API", "The billing API is untouched.", False),
    ("Don't use Tailwind.", "tailwind", "I removed Tailwind.", False),
    ("Don't say \"honestly\".", "honestly", "Dishonestly labelled data is gone.", False),
)


class ReplyBreakTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))

    def shown(self, rule, text, reply, status="rejected", transcript=True, **payload):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Port it", "quote": "Port it"}, "checks": [],
                       "items": [{"id": "I1", "text": "rule", "quote": rule, "status": status, "never": [text]}]}, handle)
        path = os.path.join(self.root, "t.jsonl")
        with open(path, "w", encoding="utf-8") as handle:
            for kind, words in (("user", "Port it"), ("assistant", reply)):
                handle.write(json.dumps({"type": kind, "message": {"role": kind, "content": [
                    {"type": "text", "text": words}]}}) + "\n")
        payload = dict({"session_id": "s1", "prompt": "Go on."}, **payload)
        if transcript:
            payload["transcript_path"] = path
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), "show", "--record", self.record],
                              input=json.dumps(payload), text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0",
                                       PYTHONIOENCODING="utf-8"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def test_the_labelled_answers(self):
        for rule, text, reply, breaks in CASES:
            with self.subTest(rule=rule, reply=reply):
                self.assertEqual(HEAD in self.shown(rule, text, reply), breaks)

    def test_it_names_the_rule_the_place_and_the_count(self):
        shown = self.shown("No em dashes.", DASH, "One %s two %s three." % (DASH, DASH))
        self.assertIn('- I1 "%s" (2 times), in "One %s two %s three.". Their words: "No em dashes."' % (DASH, DASH, DASH), shown)
        self.assertIn("Do not send the last one again.", shown)

    def test_only_a_rule_in_force_and_a_prompt_with_a_transcript(self):
        case = ("No em dashes.", DASH, "One %s two." % DASH)
        self.assertNotIn(HEAD, self.shown(*case, status="deferred"))
        self.assertNotIn(HEAD, self.shown(*case, transcript=False))
        self.assertNotIn(HEAD, self.shown(*case, transcript_path=None, transcript=False))


if __name__ == "__main__":
    unittest.main()
