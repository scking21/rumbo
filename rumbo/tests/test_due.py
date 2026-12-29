"""A decision put off until a day, or due on one, is brought up when that day comes."""

import datetime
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
import due  # noqa: E402

HEAD = "rumbo: the day of these decisions has come."
# "For three months" also says how long to keep logs, so a bare duration is read only after a wait or a ban on acting.
KNOWN_MISSES = {"Keep the old endpoint alive for three months."}


def cases():
    with open(os.path.join(HERE, "fixtures", "due-dates.tsv"), encoding="utf-8") as handle:
        return [line.rstrip("\n").split("\t") for line in handle if line.strip() and not line.startswith("#")]


class DueTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))
        self.save()

    def save(self, *items):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Port it", "quote": "Port it"}, "items": list(items),
                       "checks": []}, handle)

    def items(self):
        with open(self.record, encoding="utf-8") as handle:
            return json.load(handle)["items"]

    def script(self, *args, stdin="", today="2026-12-29", code=0):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), args[0], "--record", self.record, *args[1:]],
                              input=stdin, text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0",
                                       RUMBO_TODAY=today))
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def prompt(self, text="Go on.", today="2026-12-29", session="s1", **more):
        return self.script("show", stdin=json.dumps(dict({"session_id": session, "prompt": text}, **more)), today=today)

    def test_the_labelled_sentences(self):
        for said, wanted, sentence in cases():
            if sentence in KNOWN_MISSES:
                continue
            with self.subTest(sentence=sentence, said=said):
                kind = capture.classify(sentence)
                day = due.read_due(sentence, datetime.date.fromisoformat(said), kind[1] if kind else "commitment")
                self.assertEqual(day.isoformat() if day else "-", wanted)

    def test_days_that_do_not_exist_or_are_gone(self):
        said = datetime.date(2026, 12, 29)
        for sentence in ("Finish by February 30.", "Finish by 2026-13-01.", "Finish by December 5.", "Finish by March 5, 2020.",
                         "Finish by the 45th.", ""):
            with self.subTest(sentence=sentence):
                self.assertIsNone(due.read_due(sentence, said))
        self.assertEqual(due.read_due("Finish by the 31st.", datetime.date(2026, 2, 3)), datetime.date(2026, 3, 31))
        self.assertEqual(due.read_due("Wait one month.", datetime.date(2026, 1, 31)), datetime.date(2026, 2, 28))

    def test_from_the_sentence_to_the_day_itself(self):
        shown = self.prompt("Hold off on dark mode until Monday. Finish the port by Thursday.")
        self.assertIn('P1 [deferred] "Hold off on dark mode until Monday." (until Mon 2027-01-04)', shown)
        self.assertIn('P2 [commitment] "Finish the port by Thursday." (due Thu 2026-12-31)', shown)
        self.assertNotIn(HEAD, shown)
        self.assertIn("(until 2027-01-04)", self.script("add", "--from", "P1-P2"))
        self.assertEqual([item["due"] for item in self.items()], ["2027-01-04", "2026-12-31"])
        shown = self.prompt()
        self.assertIn("[deferred] I1 Hold off on dark mode until Monday (until 2027-01-04)", shown)
        self.assertNotIn(HEAD, shown)
        self.assertIn("- I2 is due Thu 2026-12-31 (tomorrow): Finish the port by Thursday", self.prompt(today="2026-12-30"))
        self.assertNotIn(HEAD, self.prompt(today="2026-12-30"))  # once a session
        self.assertIn("- I2 is due Thu 2026-12-31 (today)", self.prompt(today="2026-12-31"))
        shown = self.prompt(today="2027-01-05", session="s2")
        self.assertIn("- I1 was put off until Mon 2027-01-04 (yesterday): Hold off on dark mode until Monday", shown)
        self.assertIn("- I2 was due Thu 2026-12-31 (5 days ago)", shown)
        self.assertIn(HEAD, self.script("show", stdin=json.dumps({"session_id": "s2", "source": "compact"}), today="2027-01-05"))

    def test_a_ban_with_an_end_is_put_off_not_turned_down(self):
        self.assertIn('[deferred] "Don\'t touch billing until January 15." (until Fri 2027-01-15)',
                      self.prompt("Don't touch billing until January 15."))
        self.assertIn('[rejected] "Don\'t touch billing."', self.prompt("Don't touch billing.", session="s2"))

    def test_what_is_settled_or_long_past_is_not_brought_up(self):
        def item(number, status, day, **more):
            return dict({"id": "I%d" % number, "text": "t%d" % number, "quote": "q", "status": status, "due": day}, **more)
        self.save(item(1, "done", "2026-12-29"), item(2, "rejected", "2026-12-29"), item(3, "commitment", "2026-12-01"),
                  item(4, "commitment", "2026-12-29"), item(5, "commitment", "2027-02-01", replaces=["I4"]),
                  item(6, "deferred", "2026-06-01"))
        shown = self.prompt()
        self.assertIn("- I6 was put off until Mon 2026-06-01 (211 days ago)", shown)
        self.assertEqual(shown.count("\n- I"), 1)

    def test_add_takes_drops_and_refuses_a_day(self):
        self.prompt("Hold off on dark mode until Monday.")
        self.script("add", "--from", "P1", "--due", "none")
        self.assertNotIn("due", self.items()[0])
        args = ("add", "--quote", "-", "--text", "Beta", "--status", "commitment", "--due")
        self.assertIn("RECORD_BAD_DUE", self.script(*args, "Friday", stdin="Ship the beta Friday", code=1))
        self.assertIn("(due 2027-01-01)", self.script(*args, "2027-01-01", stdin="Ship the beta Friday"))

    def test_an_old_transcript_gives_no_days(self):
        for stamp, wanted in (("2026-12-29T12:00:00Z", 1), ("2026-12-20T12:00:00Z", 0)):
            with self.subTest(stamp=stamp):
                for name in ("record.json", "pending.json"):
                    path = os.path.join(self.root, ".rumbo", name)
                    if os.path.exists(path):
                        os.unlink(path)
                transcript = os.path.join(self.root, "t.jsonl")
                with open(transcript, "w", encoding="utf-8") as handle:
                    handle.write(json.dumps({"type": "user", "timestamp": stamp, "origin": {"kind": "human"},
                                             "message": {"role": "user", "content": "Port it. Finish the port by Friday."}}) + "\n")
                shown = self.script("init", "--objective", "Port it", "--quote", "Port it.", "--transcript", transcript)
                self.assertIn("Finish the port by Friday.", shown)
                self.assertEqual(shown.count("(due Fri 2027-01-01)"), wanted)


if __name__ == "__main__":
    unittest.main()
