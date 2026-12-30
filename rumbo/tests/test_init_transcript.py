"""init lists the decisions the user stated before the record existed.

A session's rules usually come in its first prompt, which is also what makes the agent start a record. The
prompt hook stores nothing without a record, so those rules were never proposed; in a session that works on
from one brief no later prompt came either. The nudge now passes init the transcript the hook was given.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")

BRIEF = ("Plan the spring release with me over the next few weeks, the budget is $900.\n\nRules:\n"
         "- Never push to main on Friday\n- Use the staging server first\n- No new dependencies")


def human(text, **fields):
    return dict({"type": "user", "uuid": "u", "origin": {"kind": "human"},
                 "message": {"role": "user", "content": text}}, **fields)


class InitTranscriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.record = os.path.join(self.tmp.name, "project", ".rumbo", "record.json")
        self.transcript = os.path.join(self.tmp.name, "session-7.jsonl")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        self.env.pop("RUMBO_KEEP_DIR", None)
        self.env.pop("CLAUDE_CODE_REMOTE", None)
        self.said(human(BRIEF))

    def said(self, *entries):
        with open(self.transcript, "w", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry) + "\n")

    def run_record(self, *args, stdin="", scripts=SCRIPTS):
        return subprocess.run([sys.executable, os.path.join(scripts, "record.py"), args[0], "--record", self.record]
                              + list(args[1:]), input=stdin, text=True, capture_output=True, env=self.env, timeout=30)

    def init(self, quote="Plan the spring release with me over the next few weeks", transcript=None, **kwargs):
        return self.run_record("init", "--objective", "Spring release", "--quote", "-", "--transcript",
                               transcript or self.transcript, stdin=quote + "\n", **kwargs)

    def nudge(self, **payload):
        return self.run_record("show", stdin=json.dumps(dict({"session_id": "session-7", "prompt": BRIEF}, **payload))).stdout

    def test_the_nudge_names_the_transcript(self):
        self.assertIn('/record.json" --transcript "%s" --objective "<goal>"' % self.transcript,
                      self.nudge(transcript_path=self.transcript))

    def test_the_nudge_leaves_out_a_path_the_shell_would_change(self):
        for path in (None, 7, "/tmp/$(touch x).jsonl", '/tmp/a"b', "/tmp/a`b`", "/tmp/a\nb", "/tmp/a\\b"):
            with self.subTest(path=path):
                self.assertIn('/record.json" --objective "<goal>"', self.nudge(session_id=str(path), transcript_path=path))

    def test_a_list_of_rules_is_enough_for_the_nudge(self):
        rules = "Fix the importer.\n\nRules:\n- Never force push\n- Keep the old flag\n- Tests before each push"
        shown = self.nudge(prompt=rules, transcript_path=self.transcript)
        self.assertIn("This message lists 3 rules that later steps and sessions have to keep", shown)
        self.assertEqual(self.nudge(prompt=rules), "")  # once a session
        # It asks; only planning words count toward the Stop gate's block and the write hold.
        for command in ("stop-gate", "pre-write"):
            done = self.run_record(command, stdin=json.dumps({"session_id": "session-7", "transcript_path": self.transcript,
                                                              "tool_input": {"file_path": "a.py", "content": "x"}}))
            self.assertEqual((done.returncode, done.stdout), (0, ""))
        for index, other in enumerate(("Fix the importer.\n- It crashes\n- It is slow\n- It logs twice",
                                       "Known issues:\n- a\n- b\n- c",
                                       "<cross-session-message>Rules:\n- a\n- b\n- c\n- d</cross-session-message>")):
            with self.subTest(other=other):
                self.assertEqual(self.nudge(session_id="n%d" % index, prompt=other), "")

    def test_two_rules_are_asked_about(self):
        self.assertIn('The user just wrote: "Never force push"; "Keep the old flag"',
                      self.nudge(session_id="two", prompt="Rules:\n- Never force push\n- Keep the old flag"))

    def test_init_lists_the_rules_of_the_brief_and_add_records_them(self):
        done = self.init()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('P2 [commitment] "Never push to main on Friday"', done.stdout)
        self.assertIn('P4 [commitment] "No new dependencies"', done.stdout)
        self.assertIn("--from P1-P4", done.stdout)
        self.assertEqual(self.run_record("add", "--from", "P2-P4").returncode, 0)
        gate = self.run_record("stop-gate", stdin=json.dumps({"session_id": "session-7", "transcript_path": self.transcript}))
        self.assertEqual((gate.returncode, gate.stdout), (0, ""))

    def test_an_objective_that_quotes_the_whole_brief_hides_no_rule(self):
        self.assertIn('"Use the staging server first"', self.init(quote=BRIEF).stdout)

    def test_the_goal_itself_is_not_listed(self):
        self.said(human("Let's book the hall for March 12. Keep the bar open."))
        done = self.init(quote="Let's book the hall for March 12.").stdout
        self.assertNotIn('"Let\'s book the hall', done)
        self.assertIn('"Keep the bar open."', done)

    def test_a_rule_taken_as_the_goals_words_is_still_listed(self):
        for rule in ("And the CSV stays as it is, we never write to it.", "Never push on Friday.", "No Redis."):
            with self.subTest(rule=rule):
                self.said(human("Write trails.py for the app. " + rule))
                self.assertRegex(self.init(quote=rule).stdout, r"RECORDED I1 \[\w+\] " + re.escape(rule))
                os.unlink(self.record)

    def test_rules_given_one_per_line_become_items(self):
        self.said(human("I'm writing a small to do list tool. I edit the file by hand too, so it has to stay readable."),
                  human("Good. Dates like 29 Dec, that's how I read them. Add a done command."),
                  human("The PDF option is out, nobody can zoom it."))
        lines = ["- I edit the file by hand too, so it has to stay readable.", "Dates like 29 Dec, that's how I read them.",
                 '"The PDF option is out, nobody can zoom it."', "Dates like 29 Dec, that's how I read them."]
        done = self.init(quote="\n".join(lines))
        self.assertIn("RECORDED I2 [commitment] Dates like 29 Dec", done.stdout)
        with open(self.record, encoding="utf-8") as handle:
            record = json.load(handle)
        self.assertEqual(record["objective"]["quote"], "I'm writing a small to do list tool.")
        self.assertEqual([(item["status"], item["quote"]) for item in record["items"]],
                         [("commitment", lines[0][2:]), ("commitment", lines[1]), ("rejected", lines[2].strip('"'))])
        self.assertEqual(self.run_record("validate").returncode, 0)

    def test_a_line_the_user_never_wrote_leaves_the_quote_as_it_is(self):
        self.said(human("Write a tool for me. Dates like 29 Dec."), human("Plain output only."))
        for quote in ("Dates like 29 Dec.\nUse tabs everywhere.", "Write a tool for me."):
            with self.subTest(quote=quote):
                self.init(quote=quote)
                with open(self.record, encoding="utf-8") as handle:
                    record = json.load(handle)
                self.assertEqual((record["objective"]["quote"], record["items"]), (quote, []))
                os.unlink(self.record)

    def test_sentences_side_by_side_that_the_agent_lists_become_items(self):
        rules = ["My bash is 3.2, so stick to what that can do.", "And comments in Dutch please."]
        self.said(human("Make sizes.sh for me today. " + " ".join(rules)))
        self.init(quote="\n".join(rules))
        with open(self.record, encoding="utf-8") as handle:
            record = json.load(handle)
        self.assertEqual([item["quote"] for item in record["items"]], rules)
        self.assertEqual(record["objective"]["quote"], "Make sizes.sh for me today.")

    def test_lines_the_user_broke_themselves_stay_the_goal(self):
        said = "Two things for the site:\nthe map has to stay\nand the shop must open"
        self.said(human(said))
        self.init(quote=said)
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["items"], [])

    def test_only_the_users_words_are_listed(self):
        self.said(human("Plan the release."),
                  {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Let's use Redis."}]}},
                  human("Let's use Kafka.", origin={"kind": "agent"}),
                  human("Let's use Celery.", isMeta=True),
                  human("<cross-session-message from=\"x\">Let's use RabbitMQ.</cross-session-message> Let's use Postgres."))
        done = self.init(quote="Plan the release.").stdout
        self.assertIn('P1 [commitment] "Let\'s use Postgres."', done)
        self.assertNotIn("P2", done.replace("P2-", ""))

    def test_they_are_shown_again_after_a_compaction(self):
        self.init()
        shown = self.run_record("show", stdin=json.dumps({"session_id": "session-7", "source": "compact"})).stdout
        self.assertIn('"Use the staging server first"', shown)

    def test_a_long_session_lists_its_latest(self):
        self.said(*[human("Let's use library%d." % n) for n in range(30)])
        done = self.init(quote="Go").stdout
        self.assertNotIn("library9.", done)
        self.assertEqual(done.count("\nP"), 20)
        self.assertIn('"Let\'s use library29."', done)

    def test_init_never_fails_on_the_transcript(self):
        os.mkdir(os.path.join(self.tmp.name, "folder"))
        for name in ("absent.jsonl", "folder"):
            with self.subTest(name=name):
                done = self.init(transcript=os.path.join(self.tmp.name, name))
                self.assertEqual((done.returncode, done.stdout), (0, ""))
                self.assertTrue(os.path.exists(self.record))
                os.unlink(self.record)
        # The Codex package bundles record.py alone.
        alone = os.path.join(self.tmp.name, "alone")
        os.mkdir(alone)
        shutil.copy(os.path.join(SCRIPTS, "record.py"), alone)
        done = self.init(scripts=alone)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertTrue(os.path.exists(self.record))


if __name__ == "__main__":
    unittest.main()
