"""A list item's words are the user's, whatever the item above it says; a brief's rules are proposed.

Folding a message puts its list on one line, so "- Don't cite blog posts" above "- Compare five
methods" read as one clause, and the Stop gate called the second item's words unverified.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import capture  # noqa: E402
import record  # noqa: E402


def heard(quote, message):
    return record._quote_in(record._fold(quote), record._fold(message))


class ListNegationTests(unittest.TestCase):
    def test_the_item_above_does_not_negate_the_next(self):
        for marks in ("---", "***", "\u2022\u2022\u2022", ("1)", "2)", "3)")):
            message = "Rules\n%s Don't cite blog posts\n%s Compare 5 methods\n%s No lidar" % tuple(marks)
            with self.subTest(marks=marks):
                self.assertTrue(heard("Compare 5 methods", message))
                self.assertTrue(heard("No lidar", message))
                self.assertTrue(heard("Don't cite blog posts", message))
        self.assertTrue(heard("Use tabs", "- [ ] Never use spaces\n- [x] Use tabs"))
        self.assertTrue(heard("Use tabs", "- Never use spaces\r\n\r\n- Use tabs"))

    def test_an_items_own_negation_still_counts(self):
        message = "Rules:\n- Use tabs\n- Don't spend $900 on it\n- Never\n  book the hotel"
        self.assertFalse(heard("spend $900", message))
        self.assertFalse(heard("book the hotel", message))

    def test_a_line_that_leads_into_the_list_governs_every_item(self):
        message = "Do not use\n- Redis\n- Kafka"
        self.assertFalse(heard("Redis", message))
        self.assertFalse(heard("Kafka", message))
        # An item's sub-items are governed by it, and the next item is not.
        message = "- Never use\n  - Redis\n  - Kafka\n- Postgres"
        self.assertFalse(heard("Redis", message))
        self.assertFalse(heard("Kafka", message))
        self.assertTrue(heard("Postgres", message))

    def test_a_dash_inside_a_line_starts_no_item(self):
        self.assertFalse(heard("spend $900", "Do not - and I mean it - spend $900"))
        self.assertFalse(heard("spend $900", "- Do not - ever - spend $900"))

    def test_text_after_the_list_is_read_as_before(self):
        self.assertFalse(heard("book it", "- Use tabs\nDon't\nbook it"))
        self.assertTrue(heard("book it", "- Don't use tabs.\nThen book it"))

    def test_a_listed_text_folds_to_the_same_characters(self):
        for text in ("a\n- b\n\n- c", "\n - b..\n\t* c\u2019s\n", "1. a\n   more\n2. b", "- a\u2028- b\n- c"):
            with self.subTest(text=text):
                plain = record._normalize(record.re.sub(r"\.{2,}", "\u2026", text.translate(record.TYPOGRAPHY)))
                folded = record._fold(text)
                self.assertEqual(folded, plain)
                self.assertEqual(hash(folded), hash(plain))
                for begin, end, _above in folded._find_items():
                    self.assertRegex(folded[begin:end], r"^(?:[-*]|\d\.) ")

    def test_the_stop_gate_accepts_a_rule_below_a_dont(self):
        with tempfile.TemporaryDirectory() as folder:
            transcript, path = os.path.join(folder, "t.jsonl"), os.path.join(folder, "record.json")
            said = "Plan the study with me.\n- Don't cite blog posts\n- Compare 5 methods"
            with open(transcript, "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"type": "user", "uuid": "u1", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": said}}) + "\n")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"version": 1, "objective": {"text": "Study", "quote": "Plan the study with me."},
                           "items": [{"id": "I1", "text": "Five methods", "quote": "Compare 5 methods",
                                      "status": "commitment"}], "checks": []}, handle)
            gate = subprocess.run([sys.executable, SCRIPT, "stop-gate", "--record", path], text=True,
                                  input=json.dumps({"session_id": "s", "transcript_path": transcript}),
                                  capture_output=True, env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(folder, "s")))
            self.assertEqual((gate.returncode, gate.stdout), (0, ""), gate.stderr)


BRIEF = ("Build the export feature this week.\n\nRules:\n- Never commit API keys.\n- Use GeoJSON, not KML.\n"
         "- Every change needs a test before it ships. That includes fixes.\n- **Size:** under 5 MB\n\n"
         "Known issues:\n- The map flickers.\n- Which phones do we test on?\n\nTell me when it is done.")
EMPTY = {"version": 1, "objective": {"text": "Export", "quote": "Build the export feature this week."}, "items": [],
         "checks": []}


class ListedRulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.record = os.path.join(self.tmp.name, "record.json")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(EMPTY, handle)

    def run_record(self, *args, payload=None):
        return subprocess.run([sys.executable, SCRIPT, args[0], "--record", self.record] + list(args[1:]), text=True,
                              input=json.dumps(payload) if payload else "", capture_output=True, env=self.env, timeout=30)

    def items(self):
        with open(self.record, encoding="utf-8") as handle:
            return json.load(handle)["items"]

    def test_the_rules_of_a_brief_are_proposed(self):
        """fixtures/briefs: D lines decide something, N lines do not. 0.3.86 proposed 3 of the 23 and 1 of the 27."""
        found = false = decisions = 0
        folder = os.path.join(ROOT, "tests", "fixtures", "briefs")
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                rows = [(line[0], line[2:].rstrip("\n")) for line in handle]
            got = [row["quote"] for row in capture.candidates("\n".join(text for _, text in rows), EMPTY, record)]
            for label, text in rows:
                hit = bool(text) and any(quote in text for quote in got)
                decisions += label == "D"
                found += label == "D" and hit
                false += label == "N" and hit
        self.assertEqual((found, decisions), (23, 23))
        self.assertEqual(false, 0)

    def test_items_are_quoted_whole_and_other_lists_are_not_rules(self):
        rows = capture.candidates(BRIEF, EMPTY, record)
        self.assertEqual([(row["status"], row["quote"]) for row in rows], [
            ("commitment", "Never commit API keys."), ("commitment", "Use GeoJSON, not KML."),
            ("commitment", "Every change needs a test before it ships. That includes fixes."),
            ("commitment", "**Size:** under 5 MB")])

    def test_a_long_message_may_hold_more_decisions_than_a_short_one(self):
        said = ["Let's use Redis.", "Never push on Friday.", "Keep the old screen.", "We'll ship the beta."]
        self.assertEqual(len(capture.candidates(" ".join(said), EMPTY, record)), 3)
        filler = " ".join("The app has a map and a list of trails that people open on their phones." for _ in range(4))
        self.assertEqual(len(capture.candidates((" %s " % filler).join(said), EMPTY, record)), 4)

    def test_one_command_records_several_in_the_users_words(self):
        shown = self.run_record("show", payload={"session_id": "s", "prompt": BRIEF}).stdout
        self.assertIn('P4 [commitment] "**Size:** under 5 MB"', shown)
        self.assertIn("--from P1-P4", shown)
        done = self.run_record("add", "--from", "P1-P2,P4")
        self.assertEqual(done.stdout.splitlines(), ["RECORDED I1 [commitment] Never commit API keys",
                                                    "RECORDED I2 [commitment] Use GeoJSON, not KML",
                                                    "RECORDED I3 [commitment] Size: under 5 MB"])
        self.assertEqual(self.items()[2], {"id": "I3", "text": "Size: under 5 MB", "quote": "**Size:** under 5 MB",
                                           "status": "commitment"})
        self.assertIn("P3 pending", self.run_record("pending").stdout)
        self.assertEqual(self.run_record("add", "--from", "P3", "--text", "Tests first").returncode, 0)
        self.assertEqual(self.run_record("pending").stdout, "No pending proposals.\n")

    def test_a_batch_records_all_or_nothing(self):
        self.run_record("show", payload={"session_id": "s", "prompt": BRIEF})
        for args, code in ((("--from", "P1-P9"), "PROPOSAL_NOT_PENDING: P5, P6"), (("--from", "P1,x"), "PROPOSAL_NOT_PENDING"),
                           (("--from", "P4-P1"), "PROPOSAL_NOT_PENDING"), (("--from", "P1-P99999"), "PROPOSAL_NOT_PENDING"),
                           (("--from", "P1,P2", "--text", "x"), "ADD_ONE_AT_A_TIME: --text"),
                           (("--from", "P1", "--from", "P2", "--replaces", "I1"), "ADD_ONE_AT_A_TIME: --replaces")):
            with self.subTest(args=args):
                done = self.run_record("add", *args)
                self.assertEqual(done.returncode, 1)
                self.assertTrue(done.stdout.startswith(code), done.stdout)
                self.assertEqual(self.items(), [])

    def test_a_refusal_kept_in_the_users_words_is_a_commitment_to_it(self):
        self.run_record("show", payload={"session_id": "s", "prompt": "Don't use Mapbox. Skip the iPad layout."})
        done = self.run_record("add", "--from", "P1,P2").stdout
        self.assertIn("I1 [commitment] Don't use Mapbox\n", done)
        self.assertIn("I2 [rejected] Skip the iPad layout\n", done)

    def test_the_summary_prints_the_users_words_once(self):
        self.run_record("show", payload={"session_id": "s", "prompt": BRIEF})
        self.run_record("add", "--from", "P1-P2")
        self.run_record("add", "--from", "P3", "--text", "Tests come first")
        shown = self.run_record("show").stdout
        self.assertEqual(shown.count("Never commit API keys"), 1)
        self.assertIn('Recorded quote I3: "Every change needs a test before it ships. That includes fixes."', shown)


if __name__ == "__main__":
    unittest.main()
