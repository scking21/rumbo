"""What another session changed in the record is named once at the next prompt; what this session changed is not."""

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
import changes  # noqa: E402

HEAD = "rumbo: changed in the record since your last turn"


def item(key, text, quote=None, status="commitment", **more):
    return dict({"id": key, "text": text, "quote": quote or text + ".", "status": status}, **more)


START = [item("I1", "Use Postgres"), item("I2", 'Call it "Trail Mix"'), item("I3", "Ship on Friday"),
         item("I4", "No dark mode", status="rejected"), item("I10", "Two decimals")]


class ChangesTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, ".rumbo", "record.json")
        self.transcript = os.path.join(self.root, "t.jsonl")
        os.mkdir(os.path.dirname(self.record))
        self.save(START)

    def save(self, items, objective="Port it"):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": objective, "quote": objective}, "items": items, "checks": []}, handle)

    def items(self):
        with open(self.record, encoding="utf-8") as handle:
            return json.load(handle)["items"]

    def script(self, *args, stdin=""):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), args[0], "--record", self.record, *args[1:]],
                              input=stdin, text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
        return done.stdout

    def prompt(self, session="s1", limit=9000, **more):
        shown = self.script("show", "--max-chars", str(limit), stdin=json.dumps(dict({"session_id": session, "prompt": "Go on.",
                                                           "transcript_path": self.transcript}, **more)))
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "attachment", "attachment": {"type": "hook_success", "content": shown}}) + "\n")
        _before, head, rest = shown.partition(HEAD)
        return [line[2:] for line in rest.split("\n")[1:] if line.startswith("- ")] if head else []

    def say(self, *blocks, kind="assistant"):
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": kind, "message": {"role": kind, "content": list(blocks)}}) + "\n")

    def call(self, name="Bash", result="", **given):
        self.say({"type": "tool_use", "id": "t", "name": name, "input": given})
        self.say({"type": "tool_result", "tool_use_id": "t", "content": result}, kind="user")

    def test_what_another_session_changed_is_named_once(self):
        self.assertEqual(self.prompt(), [])
        self.save([item("I1", "Use MySQL"), START[1], item("I3", "Ship on Friday", status="deferred", due="2027-01-04"),
                   item("I10", "Two decimals"), item("I11", "No Redis", status="rejected")])
        self.assertEqual(self.prompt(), [
            'I1 is now [commitment] "Use MySQL" (was [commitment] "Use Postgres")',
            'I3 is now [deferred] "Ship on Friday" (until 2027-01-04) (was [commitment])',
            'I11 is new: [rejected] "No Redis"', 'I4 was taken out (was [rejected] "No dark mode")'])
        self.assertEqual(self.prompt(), [])

    def test_what_this_session_changed_is_not(self):
        script = 'python3 "/p/rumbo/scripts/record.py" '
        later = [
            (item("I11", "No Redis", status="rejected"),
             lambda: self.call(command=script + "add --quote - --text 'No Redis' --status rejected", result="RECORDED I11 [rejected] No Redis")),
            (item("I12", "Ask before pushing"),
             lambda: self.call(command=script + "add --from P2", result="RECORDED I12 [commitment] Ask before pushing")),
            (item("I2", 'Call it "Summit"'),
             lambda: self.call("Edit", file_path=self.record, old_string='"Call it \\"Trail Mix\\""', new_string='"Call it \\"Summit\\""')),
            (item("I3", "Ship on Friday", status="done"), lambda: self.call(command=script + "done I3 --record x")),
            (item("I10", "Three decimals"),
             lambda: self.call(command="python3 - <<'EOF'\nr['items'][4]['text'] = \"Three decimals\"\nEOF")),
        ]
        self.prompt()
        for row, told in later:
            with self.subTest(row=row):
                told()
                self.save([row if old["id"] == row["id"] else old for old in self.items()] +
                          ([row] if row["id"] not in [old["id"] for old in self.items()] else []))
                self.assertEqual(self.prompt(), [])

    def test_a_mix_names_only_the_other_one(self):
        self.prompt()
        self.call(command="python3 record.py add --text 'No Redis'", result="RECORDED I11 [commitment] No Redis")
        self.save(START[:4] + [item("I11", "No Redis"), item("I12", "Use Vue")])
        self.assertEqual(self.prompt(), ['I12 is new: [commitment] "Use Vue"',
                                         'I10 was taken out (was [commitment] "Two decimals")'])

    def test_the_hooks_own_lines_are_not_this_sessions_work(self):
        self.prompt()
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "attachment", "attachment": {"content": 'python3 record.py "user" Use MySQL I1'}}) + "\n")
        self.save([item("I1", "Use MySQL")] + START[1:])
        self.assertEqual(len(self.prompt()), 1)

    def test_a_new_session_or_another_record_starts_afresh(self):
        self.prompt()
        self.save(START[1:], objective="Port the map")
        self.assertEqual(self.prompt(session="s2"), [])
        self.assertEqual(self.prompt()[0], 'Objective: now "Port the map"')

    def test_after_a_compaction_too_and_never_more_than_five(self):
        self.prompt()
        self.save(START + [item("N%d" % n, "Rule number %d" % n) for n in range(9)])
        out = self.prompt(source="compact", prompt=None)
        self.assertEqual((len(out), out[-1]), (6, "4 more changed; read the record again"))

    def test_a_broken_or_missing_marker_or_transcript_does_no_harm(self):
        self.prompt()
        state = os.path.join(self.root, "state")
        marker = next(os.path.join(state, name) for name in os.listdir(state) if name.endswith(".saw"))
        self.assertEqual(os.stat(marker).st_mode & 0o077, 0)
        for text in ("", "[]", '{"record": 1}', '{"record": %s, "state": {}, "at": "x"}' % json.dumps(changes.digest(os.path.realpath(self.record)))):
            with open(marker, "w", encoding="utf-8") as handle:
                handle.write(text)
            self.prompt()
        self.save(START[:4])
        self.assertEqual(self.prompt(transcript_path="/nowhere/t.jsonl"), ["1 that this conversation was not shown was taken out"])

    def test_one_that_was_only_listed_as_not_shown_keeps_its_id(self):
        many = [item("N%d" % n, "Rule number %d about the way that part of the app is built" % n) for n in range(1, 41)]
        self.save(many)
        self.assertEqual(self.prompt(limit=1400), [])
        self.save([row if row["id"] != "N21" else item("N21", "Another wording") for row in many if row["id"] != "N20"])
        self.assertEqual(self.prompt(limit=1400), ['N21 is now [commitment] "Another wording"', "N20 was taken out"])

    def test_the_state_directory_holds_no_words(self):
        self.prompt()
        self.save([item("SECRETID", "SECRETTEXT")], objective="SECRETGOAL")
        self.prompt()
        state = os.path.join(self.root, "state")
        for name in os.listdir(state):
            with open(os.path.join(state, name), encoding="utf-8") as handle:
                text = handle.read()
            for words in ("SECRET", "Postgres", "Port it", self.root):
                self.assertNotIn(words, text, name)

    def test_a_long_transcript_is_read_quickly(self):
        self.prompt()
        line = json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": "x = 1\n" * 2000}]}}) + "\n"
        with open(self.transcript, "w", encoding="utf-8") as handle:
            handle.write(line * (30 * 1024 * 1024 // len(line)))
        before = changes.state({"objective": {"text": "g"}, "items": []})
        start = time.perf_counter()
        self.assertEqual(len(changes.lines(before, {"objective": {"text": "g"}, "items": [START[0]]}, self.transcript, 0)), 2)
        self.assertLess(time.perf_counter() - start, 6)


if __name__ == "__main__":
    unittest.main()
