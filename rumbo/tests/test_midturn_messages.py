"""What the user types while the agent works is proposed too: no prompt hook runs for such a message."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(os.path.dirname(HERE), "scripts", "hook.py")
HEAD = "rumbo: the user typed this while you worked"
RECORD = {"version": 1, "objective": {"text": "Port the billing job", "quote": "Port the billing job"},
          "items": [], "checks": []}


def typed(text):
    return {"type": "user", "origin": {"kind": "human"}, "message": {"role": "user", "content": text}}


def queued(text, kind="human", mode="prompt", **flags):
    return {"type": "attachment", "attachment": dict({"type": "queued_command", "commandMode": mode, "prompt": text,
                                                      "origin": {"kind": kind}}, **flags)}


def tool(text="ok"):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


class MidturnMessagesTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        os.mkdir(os.path.dirname(self.record))
        self.save(RECORD)
        self.transcript = os.path.join(self.root, "s1.jsonl")
        self.say(typed("Port the billing job"), tool())

    def save(self, record):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(record, handle)

    def say(self, *entries, end="\n"):
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write("\n".join(map(json.dumps, entries)) + end)

    def hook(self, command, session="s1", **payload):
        payload = dict({"session_id": session, "transcript_path": self.transcript, "cwd": self.root}, **payload)
        done = subprocess.run([sys.executable, HOOK, command, "--record", self.record], input=json.dumps(payload),
                              text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state")))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def prompt(self, text="How far are you?", **payload):
        self.say(typed(text))
        return self.hook("show", prompt=text, **payload)

    def write(self, **payload):
        out = self.hook("pre-write", **dict(dict(tool_name="Write", tool_input={
            "file_path": os.path.join(self.root, "a.py"), "content": "x = 1\n"}), **payload))
        return json.loads(out)["hookSpecificOutput"] if out else {}

    def pending(self):
        path = os.path.join(self.root, ".rumbo", "pending.json")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [row["quote"] for row in json.load(handle)["proposals"]]

    def test_the_next_write_shows_it_once_and_goes_ahead(self):
        self.assertEqual(self.write(), {})
        self.say(queued("Use Postgres, not MySQL."), tool())
        output = self.write()
        self.assertNotIn("permissionDecision", output)
        self.assertIn(HEAD, output["additionalContext"])
        self.assertIn('"Use Postgres, not MySQL."', output["additionalContext"])
        self.assertIn("--from P<n>", output["additionalContext"])
        self.assertEqual(self.write(), {})
        self.assertNotIn(HEAD, self.prompt())
        self.assertEqual(self.pending(), ["Use Postgres, not MySQL."])

    def test_the_next_prompt_shows_it_when_no_file_was_written(self):
        self.prompt("Carry on.")
        self.say(queued("Never touch the staging database."), tool("x" * 400000))  # far behind the tail by now
        shown = self.prompt("Also keep the old endpoint for now, always.")
        self.assertIn(HEAD, shown)
        self.assertLess(shown.index("Never touch the staging database."), shown.index("Also keep the old endpoint"))
        self.assertEqual(shown.count("Record the ones that affect later work"), 1)
        self.assertNotIn(HEAD, self.prompt())

    def test_a_held_write_carries_it_in_the_reason(self):
        self.save(dict(RECORD, items=[{"id": "I1", "text": "Cache in Redis", "status": "exploring",
                                       "quote": "maybe cache it in Redis"}]))
        self.say(queued("Use Postgres, not MySQL."))
        output = self.write(tool_input={"file_path": os.path.join(self.root, "a.md"), "content": "Cache in Redis (I1)"})
        self.assertEqual(output["permissionDecision"], "deny")
        self.assertIn("NOT DECIDED I1", output["permissionDecisionReason"])
        self.assertIn(HEAD, output["permissionDecisionReason"])
        self.assertNotIn("additionalContext", output)

    def test_only_the_users_own_words_count(self):
        self.say(queued("Always deploy on Friday.", kind="agent"), queued("Always deploy on Monday.", mode="bash"),
                 queued("Always deploy on Sunday.", isMeta=True), tool("Always deploy at noon."),
                 queued("<task-notification>Always deploy at 9 am.</task-notification>"),
                 queued("Is it done yet?"), [1, "queued_command"])
        self.assertEqual(self.write(), {})
        self.assertNotIn(HEAD, self.prompt())
        self.assertEqual(self.pending(), [])

    def test_a_subagents_write_leaves_it_to_the_main_agent(self):
        self.say(queued("Use Postgres, not MySQL."))
        self.assertEqual(self.write(agent_id="a1"), {})
        self.assertIn(HEAD, self.write()["additionalContext"])

    def test_what_is_recorded_or_dismissed_is_not_shown(self):
        self.save(dict(RECORD, items=[{"id": "I1", "text": "Postgres", "status": "commitment",
                                       "quote": "Use Postgres, not MySQL."}]))
        self.say(queued("Use Postgres, not MySQL."))
        self.assertEqual(self.write(), {})

    def test_a_half_written_line_waits(self):
        self.write()
        line = json.dumps(queued("Use Postgres, not MySQL."))
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write(line[:40])
        self.assertEqual(self.write(), {})
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write(line[40:] + "\n")
        self.assertIn(HEAD, self.write()["additionalContext"])

    def test_without_a_record_a_session_or_a_transcript_it_is_silent(self):
        self.say(queued("Use Postgres, not MySQL."))
        self.assertEqual(self.write(session=None), {})
        self.assertEqual(self.write(transcript_path=self.root), {})
        self.assertEqual(self.write(transcript_path=os.path.join(self.root, "none")), {})
        os.unlink(self.record)
        self.assertEqual(self.write(), {})

    def test_a_shorter_transcript_is_read_again(self):
        self.say(tool("y" * 5000))
        self.write()
        os.unlink(self.transcript)
        self.say(typed("Port the billing job"), queued("Use Postgres, not MySQL."))
        self.assertIn(HEAD, self.write()["additionalContext"])

    def test_init_with_the_transcript_marks_what_it_listed(self):
        os.unlink(self.record)
        self.say(queued("Use Postgres, not MySQL."))
        done = subprocess.run([sys.executable, HOOK, "init", "--record", self.record, "--objective", "Port it",
                               "--quote", "Port the billing job", "--transcript", self.transcript], text=True,
                              capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state")))
        self.assertIn("Use Postgres, not MySQL.", done.stdout)
        self.assertEqual(self.write(), {})
        self.say(queued("Never touch the staging database."))
        self.assertIn("staging", self.write()["additionalContext"])


if __name__ == "__main__":
    unittest.main()
