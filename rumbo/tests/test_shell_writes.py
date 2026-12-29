"""A file written by a shell command gets the look a file write gets: agents often write that way."""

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

REDIS = {"id": "I1", "text": "Redis cache", "status": "exploring", "quote": "maybe a Redis cache"}
PLAN = "cat > plan.md <<'EOF'\n# Plan\nWe add a Redis cache (I1).\nEOF\n"


def typed(text):
    return {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}}


def queued(text):
    return {"type": "attachment", "attachment": {"type": "queued_command", "commandMode": "prompt", "prompt": text,
                                                 "origin": {"kind": "human"}}}


class ShellWritesTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))
        self.save(REDIS)
        self.transcript = os.path.join(self.root, "s1.jsonl")
        self.say(typed("Port the job"))

    def save(self, *items):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Port it", "quote": "Port the job"}, "items": list(items),
                       "checks": []}, handle)

    def say(self, *entries):
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.writelines(json.dumps(entry) + "\n" for entry in entries)

    def hook(self, script, trace=False, **payload):
        payload = dict({"session_id": "s1", "transcript_path": self.transcript, "cwd": self.root}, **payload)
        done = subprocess.run((["/bin/sh", "-x"] if trace else []) + [os.path.join(SCRIPTS, script)],
                              input=json.dumps(payload), text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_PROJECT_DIR=self.root, RUMBO_LOG="0",
                                       RUMBO_STATE_DIR=os.path.join(self.root, "state")))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stderr if trace else done.stdout

    def run_command(self, command, **more):
        out = self.hook("pre-command.sh", tool_name="Bash", tool_input={"command": command}, **more)
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def test_what_a_command_writes(self):
        for command, writes in (
                ("cat > plan.md <<'EOF'\n# Plan\n- a | b; c\nEOF\ngit add plan.md", [("plan.md", "# Plan\n- a | b; c\n")]),
                ('cat <<EOF | tee -a "my plan.md" >/dev/null\nx\nEOF', [("my plan.md", "x\n")]),
                ("mkdir -p d && cat <<\"E\" >> d/x.txt && ls\nhi 'there\nE\necho 1", [("d/x.txt", "hi 'there\n")]),
                ("cat > a <<'A'\n1\nA\ncat > b <<-B\n2\n\tB", [("a", "1\n"), ("b", "2\n")]),
                ("sudo tee /etc/x <<EOF >/dev/null\nk=v\nEOF", [("/etc/x", "k=v\n")]),
                ("cat > f <<EOF\nno end", [("f", "no end")]),
                ("python3 - <<'EOF'\nopen('a', 'w')\nEOF", []), ("cat a > b", []), ("cat <<< hi > x", []),
                ("git commit -F - <<'EOF'\nfix > all\nEOF", []), ("cat <<'EOF'\nshown > only\nEOF", []),
                ("echo '<<EOF' > a\nls", []), ("echo $((1 << 3)) > a", []), ("cat <<", []), ("", [])):
            with self.subTest(command=command):
                self.assertEqual(forbids.shell_writes(command), writes)

    def test_a_plan_written_by_the_shell_is_held_like_a_write(self):
        output = self.run_command(PLAN)
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn("NOT DECIDED I1 [exploring]: Redis cache", output["permissionDecisionReason"])
        self.assertEqual(self.run_command(PLAN), {})

    def test_a_write_about_something_else_is_not(self):
        for command in ("cat > a.py <<'EOF'\nprint(1)\nEOF\n", "cat > .rumbo/x.json <<'EOF'\nRedis cache I1\nEOF\n",
                        "cat > \"$ROOT/.rumbo/x.json\" <<'EOF'\nRedis cache I1\nEOF\n",
                        "python3 - <<'EOF'\n# Redis cache I1\nEOF\n", "grep -rn 'Redis cache' ."):
            with self.subTest(command=command):
                self.assertEqual(self.run_command(command), {})

    def test_what_the_user_typed_meanwhile_shows_at_the_next_command(self):
        self.assertEqual(self.run_command("npm test"), {})
        self.say(queued("Use Postgres, not MySQL."))
        output = self.run_command("npm test")
        self.assertNotIn("permissionDecision", output)
        self.assertIn('"Use Postgres, not MySQL."', output["additionalContext"])
        self.assertEqual(self.run_command("npm test"), {})

    def test_what_the_user_typed_before_a_compaction_shows_after_it(self):
        self.say(queued("Use Postgres, not MySQL."))
        shown = self.hook("show.sh", source="compact", hook_event_name="SessionStart")
        self.assertIn("the user typed this while you worked", shown)
        self.assertEqual(shown.count('"Use Postgres, not MySQL."'), 1)
        again = self.hook("show.sh", source="compact", hook_event_name="SessionStart")
        self.assertIn("shown before the compaction", again)

    def test_a_planning_session_without_a_record_is_held_once(self):
        os.unlink(self.record)
        for prompt in ("Plan the launch for May 9 with a $900 budget.", "The deadline is May 12."):
            self.hook("show.sh", prompt=prompt)
        self.assertIn("there is no decision record", self.run_command(PLAN)["permissionDecisionReason"])
        self.assertEqual(self.run_command(PLAN), {})

    def test_an_ordinary_command_starts_no_python(self):
        self.assertNotIn("hook.py", self.hook("pre-command.sh", trace=True, tool_input={"command": "npm test"}))
        self.assertNotIn("hook.py", self.hook("pre-command.sh", trace=True, transcript_path="",
                                              tool_input={"command": "echo '\"transcript_path\": \"/etc/passwd\"'"}))
        self.assertIn("hook.py", self.hook("pre-command.sh", trace=True, tool_input={"command": PLAN}))

    def test_a_long_command_is_read_fast(self):
        import time
        start = time.perf_counter()
        forbids.shell_writes("cat > a <<'EOF'\n" + "a line; with | marks & 'quotes\n" * 40000 + "EOF\n" + "x;" * 40000)
        forbids.shell_writes("cat << x " * 5000)
        self.assertLess(time.perf_counter() - start, 3)


if __name__ == "__main__":
    unittest.main()
