"""Exact text the user ruled out is held before it is written or run (an item's "never")."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import forbids  # noqa: E402

RULE = 'Never add a "Generated with" line to commits or notes.'


class ForbidsTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))
        self.item = {"id": "I1", "text": "No attribution", "status": "commitment", "quote": RULE,
                     "never": ["Generated with"]}
        self.save(self.item)

    def save(self, *items):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Ship", "quote": "Ship the port"}, "items": list(items),
                       "checks": []}, handle)

    def env(self):
        return dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), CLAUDE_PLUGIN_ROOT=ROOT,
                    CLAUDE_PROJECT_DIR=self.root, RUMBO_LOG="0")

    def hook(self, script, tool_input, session="s1", **payload):
        payload = dict({"session_id": session, "cwd": self.root, "tool_input": tool_input}, **payload)
        done = subprocess.run([os.path.join(SCRIPTS, script)], input=json.dumps(payload), text=True,
                              capture_output=True, env=self.env(), cwd=self.root)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        output = json.loads(done.stdout)["hookSpecificOutput"] if done.stdout else {}
        return output.get("permissionDecisionReason") if output.get("permissionDecision") == "deny" else None

    def run_command(self, command, **more):
        return self.hook("pre-command.sh", {"command": command}, **more)

    def write(self, content, name="notes.md", **more):
        return self.hook("pre-write.sh", {"file_path": os.path.join(self.root, name), "content": content}, **more)

    def script(self, *args, stdin=None):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "record.py"), args[0], "--record", self.record,
                               *args[1:]], input=stdin, text=True, capture_output=True, env=self.env(), cwd=self.root)
        return done.returncode, done.stdout + done.stderr

    def test_a_commit_with_it_is_held_and_the_clean_one_runs(self):
        reason = self.run_command('git commit -m "fix: rounding" -m "generated  with Claude Code"')
        self.assertIn('- "Generated with", by I1: "%s"' % RULE, reason)
        self.assertIn("this command was held before it ran", reason)
        self.assertIsNone(self.run_command('git commit -m "fix: rounding"'))
        self.assertIsNotNone(self.run_command("git commit -F - <<'EOF'\nfix: don't round\n\nGenerated with X\nEOF\n"))

    def test_the_same_command_or_file_is_held_once(self):
        command = 'git commit -m "Generated with X"'
        self.assertIsNotNone(self.run_command(command))
        self.assertIsNone(self.run_command(command))
        self.assertIsNotNone(self.run_command(command, session="s2"))
        self.assertIn("this write was held before it was made", self.write("Generated with X"))
        self.assertIsNone(self.write("Generated with X, as the user asked"))
        self.assertIsNotNone(self.write("Generated with X", name="other.md"))

    def test_looking_for_it_is_no_use_of_it(self):
        for command in ('grep -rn "Generated with" .', 'git log | grep "Generated with"', "rg 'x|Generated with' docs",
                        'git log --grep "Generated with"', 'LC_ALL=C grep -c "Generated with" a.md && ls',
                        'python3 "%s/record.py" add --quote - <<\'Q\'\nNever "Generated with"\nQ\n' % SCRIPTS):
            with self.subTest(command=command):
                self.assertIsNone(self.run_command(command))
        self.assertIsNotNone(self.run_command('grep x a.md; echo "Generated with X" >> a.md'))

    def test_only_added_text_counts(self):
        path = os.path.join(self.root, "old.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Generated with X\n")
        self.assertIsNone(self.write("Generated with X\nmore\n", name="old.md"))
        self.assertIsNone(self.hook("pre-write.sh", {"file_path": path, "old_string": "Generated with X",
                                                     "new_string": "Generated with Y"}))
        self.assertIsNotNone(self.hook("pre-write.sh", {"file_path": path, "edits": [
            {"old_string": "a", "new_string": "Generated with Y"}]}))

    def test_a_rule_out_of_force_holds_nothing(self):
        after = {"id": "I2", "text": "Attribution is fine", "status": "commitment", "quote": "ok, add it",
                 "replaces": ["I1"]}
        for items in ((self.item, after), (dict(self.item, status="done"),), (dict(self.item, status="exploring"),),
                      ({k: v for k, v in self.item.items() if k != "never"},)):
            self.save(*items)
            self.assertIsNone(self.run_command('git commit -m "Generated with X"'))
        self.save(dict(self.item, status="rejected"))
        self.assertIsNotNone(self.run_command('git commit -m "Generated with X"'))

    def test_whole_words_and_flags(self):
        self.save(dict(self.item, never=["--force", "\u2014", "leverage"]))
        for text, held in (("git push --force-with-lease", False), ("git push --force", True),
                           ("echo leveraged", False), ("echo Leverage.", True), ("echo 'a \u2014 b'", True),
                           ("echo 'a - b'", False)):
            with self.subTest(text=text):
                self.assertEqual(self.run_command(text) is not None, held)

    def test_a_session_is_held_at_most_so_often_and_never_without_a_marker(self):
        self.assertIsNone(self.run_command('echo "Generated with X"', session=None))
        held = sum(self.run_command('echo "Generated with %d"' % n) is not None for n in range(forbids.MAX_HOLDS + 2))
        self.assertEqual(held, forbids.MAX_HOLDS)

    def test_a_hold_for_open_items_is_told_together(self):
        self.save(self.item, {"id": "I2", "text": "Redis cache", "status": "exploring", "quote": "maybe a Redis cache"})
        reason = self.write("Redis cache (I2). Generated with X")
        self.assertIn("Generated with", reason)
        self.assertIn("NOT DECIDED I2", reason)
        self.assertIsNone(self.write("Redis cache (I2). Generated with X"))

    def test_the_records_own_files_are_not_held(self):
        self.assertIsNone(self.write("Generated with", name=".rumbo/draft.json"))

    def test_the_command_hook_starts_no_python_without_a_rule(self):
        self.save({k: v for k, v in self.item.items() if k != "never"})
        done = subprocess.run(["/bin/sh", "-x", os.path.join(SCRIPTS, "pre-command.sh")], input="{}", text=True,
                              capture_output=True, env=self.env())
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertNotIn("hook.py", done.stderr)

    def test_the_never_command_sets_adds_and_clears(self):
        self.save(dict(self.item, never=None), {"id": "I2", "text": "x", "status": "exploring", "quote": "maybe x"})
        self.assertEqual(self.script("never", "I1", "Generated with", "Co-Authored-By"),
                         (0, 'HOLDS I1: a write or command that adds "Generated with" or "Co-Authored-By" is held once '
                             "before it goes through\n"))
        self.assertIsNotNone(self.run_command('git commit -m "co-authored-by: X"'))
        self.assertEqual(self.script("never", "I1", "--clear"), (0, "CLEARED I1: nothing is held for it\n"))
        self.assertIsNone(self.run_command('git commit -m "Co-Authored-By: Y"'))
        self.assertIn("holds nothing while its status is exploring", self.script("never", "I2", "foo")[1])
        for args, code, said in ((("I9", "foo"), 1, "ITEM_NOT_FOUND"), (("I1",), 2, "NEVER_USAGE"),
                                 (("I1", "of"), 1, "RECORD_BAD_NEVER"), (("I1", "x" * 201), 1, "RECORD_BAD_NEVER"),
                                 (("I1", "foo", "--clear"), 2, "NEVER_USAGE")):
            with self.subTest(args=args):
                got, out = self.script("never", *args)
                self.assertEqual(got, code)
                self.assertIn(said, out)

    def test_add_suggests_the_command(self):
        self.save()
        code, out = self.script("add", "--quote", "-", "--text", "No attribution", "--status", "commitment", stdin=RULE)
        self.assertEqual(code, 0, out)
        self.assertIn("never --record", out)
        self.assertIn(" I1 'Generated with'", out)
        code, out = self.script("add", "--quote", "-", "--text", "Postgres", "--status", "commitment", stdin="Use Postgres.")
        self.assertNotIn("never --record", out)

    def test_what_a_rule_suggests(self):
        for quote, texts in (
                ('Never add any attribution, Co-Authored-By Claude or "Generated with" line.', ["Co-Authored-By", "Generated with"]),
                ("No em dashes in prose you write for me.", ["\u2014"]), ("Don't force push.", ["--force"]),
                ("Never use `console.log` in src.", ["console.log"]), ('Never push to "main".', []),
                ('Use the word "tenant" everywhere.', []), ("Don't touch it, it's the user's.", [])):
            with self.subTest(quote=quote):
                self.assertEqual(forbids.suggestions(quote), texts)

    def test_the_names_a_rule_suggests(self):
        for quote, names in (
                ("Never use Redis for the queue.", ["Redis"]),
                ("No GraphQL.", ["GraphQL"]),
                ("Don't use Tailwind.", ["Tailwind"]),
                ("Mapbox is out.", ["Mapbox"]),
                ("No jQuery, please.", ["jQuery"]),
                ("Do not install Docker or Podman.", ["Docker", "Podman"]),
                ("Avoid Next.js.", ["Next.js"]),
                ("We don't use Kafka anymore.", ["Kafka"]),
                ("Never add Sentry.", ["Sentry"]),
                ("MongoDB is off the table.", ["MongoDB"]),
                ("No Windows build.", []),
                ("No meetings on Friday.", []),
                ("Don't email Dana.", []),
                ("Use Postgres.", []),
                ("Don't merge PR 12.", []),
                ("No English version.", []),
                ("Never use Redis unless I say so.", []),
                ("Use Postgres instead of Redis.", []),
                ("Don't touch the README.", []),
                ("No tabs.", []),
                ("Never push on Monday.", []),
                ("I don't want a summary.", []),
                ("Don't write to Notion yet.", []),
                ("Please don't bring in Webpack for this.", ["Webpack"]),
                ("No Firebase or Supabase.", ["Firebase", "Supabase"]),
                ("Never import Lodash.", ["Lodash"]),
                ("Stop using Moment.js.", ["Moment.js"]),
                ("Let's not use Selenium here.", ["Selenium"]),
                ("TypeORM is banned.", ["TypeORM"]),
                ("We should not go with AWS.", ["AWS"]),
                ("Skip Storybook.", ["Storybook"]),
                ("Do it without Electron.", ["Electron"]),
                ("Don't include Table 3.", []),
                ("No Slack messages at night.", []),
                ("Never use CAPITALS in headings.", []),
                ("Avoid Section 4.", []),
                ("Don't add Lee as a reviewer.", []),
                ("No, use Vue.", []),
                ("Not Monday.", []),
                ("Don't use the API key.", []),
                ("Drop the Chicago trip.", []),
                ("Never use Latin.", []),
                ("No PDF export.", []),
                ("Don't bring in Terraform.", ["Terraform"]),
                ("No Bootstrap in this project.", ["Bootstrap"]),
                ("Never switch to Yarn.", ["Yarn"]),
                ("We won't use OpenSSL here.", ["OpenSSL"]),
                ("Avoid Celery and RabbitMQ.", ["Celery", "RabbitMQ"]),
                ("Drop Babel.", ["Babel"]),
                ("Elasticsearch is out.", ["Elasticsearch"]),
                ("Don't use Dana's draft.", []),
                ("No Mac support.", []),
                ("Never include Appendix B.", []),
                ("Skip Chapter 3.", []),
                ("Don't add me to Slack.", []),
                ("No emails to Lee.", []),
                ("Never deploy without QA.", []),
                ("Don't use First Person.", [])):
            with self.subTest(quote=quote):
                self.assertEqual(forbids.suggestions(quote), names)

    def test_from_the_rule_to_the_held_write(self):
        self.save()
        _code, out = self.script("add", "--quote", "-", "--status", "rejected", "--text", "No Redis", "--id", "R1",
                                 stdin="Never use Redis for the queue.")
        self.assertIn(" R1 Redis", out)
        self.assertIsNone(self.write("import redis", name="a.py"))
        self.script("never", "R1", "Redis")
        self.assertIn('- "Redis", by R1: "Never use Redis for the queue."', self.write("import redis", name="b.py"))
        self.assertIsNotNone(self.run_command("pip install redis"))
        self.assertIsNone(self.write("import predis", name="c.py"))
        self.assertIsNone(self.run_command("pip install psycopg"))


if __name__ == "__main__":
    unittest.main()
