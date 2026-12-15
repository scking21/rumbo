"""Decision capture: the prompt hook proposes the user's decision sentences, and `add` records one.

A proposal holds one exact sentence of the user's typed words, found the way the
Stop gate's quote check finds it, so an item recorded from it passes provenance.
Nothing here blocks: unrecorded proposals lapse.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
SCRIPT = os.path.join(SCRIPTS, "record.py")
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "workshop.json")
sys.path.insert(0, SCRIPTS)
import capture  # noqa: E402
import record  # noqa: E402

MESSAGE = "Thanks for the draft. Let's not book the ropes course yet. From now on, keep every session under 75 minutes."
GOAL = "Plan the spring workshop with me over the next few weeks."
PROPOSED = "may hold decisions"


def user(text, n=0):
    return {"type": "user", "uuid": "u%d" % n, "origin": {"kind": "human"}, "message": {"role": "user", "content": text}}


def assistant(content, n=0):
    return {"type": "assistant", "uuid": "a%d" % n, "message": {"role": "assistant", "content": content}}


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        self.dir = os.path.join(self.tmp.name, "project", ".rumbo")
        os.makedirs(self.dir)
        self.record = os.path.join(self.dir, "record.json")
        with open(FIXTURE, encoding="utf-8") as handle:
            self.fixture = json.load(handle)
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_record(self, args, payload=None, stdin=None, record_path=None):
        proc = subprocess.run([sys.executable, SCRIPT] + args + ["--record", record_path or self.record],
                              input=json.dumps(payload) if payload is not None else stdin, text=True,
                              capture_output=True, env=self.env, timeout=30)
        return proc

    def show(self, prompt=None, session="s1", **payload):
        if prompt is not None:
            payload["prompt"] = prompt
        return self.run_record(["show"], dict(payload, session_id=session)).stdout

    def write(self, document, path=None):
        with open(path or self.record, "w", encoding="utf-8") as handle:
            json.dump(document, handle)

    def store(self):
        with open(os.path.join(self.dir, "pending.json"), encoding="utf-8") as handle:
            return json.load(handle)

    def lines(self, entries):
        with open(self.transcript, "w", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry) + "\n")

    def test_a_decision_sentence_is_proposed_and_recorded_with_its_exact_words(self):
        # Floats written in unusual forms must survive the rewrite unchanged.
        raw = json.dumps(self.fixture, indent=2).rstrip("}\n").rstrip() + ',\n  "note_numbers": [0.1, 1e2, 1500.50, 3.0]\n}\n'
        with open(self.record, "w", encoding="utf-8") as handle:
            handle.write(raw)
        out = self.show(MESSAGE, transcript_path=self.transcript)
        self.assertIn("P1 [deferred]", out)
        self.assertIn("P2 [commitment]", out)
        self.assertIn(' add --record "%s" --from P<n>' % self.record, out)
        rows = self.store()["proposals"]
        self.assertEqual([row["quote"] for row in rows],
                         ["Let's not book the ropes course yet.", "From now on, keep every session under 75 minutes."])
        self.assertEqual(rows[1].get("scope"), "From now on")

        added = self.run_record(["add", "--from", "P2", "--text", "Sessions stay under 75 minutes"])
        self.assertEqual(added.returncode, 0, added.stdout + added.stderr)
        self.assertTrue(added.stdout.startswith("RECORDED I"))
        with open(self.record, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn('"note_numbers": [\n    0.1,\n    1e2,\n    1500.50,\n    3.0\n  ]', text)
        after = json.loads(text)
        item = after["items"][-1]
        self.assertEqual((item["quote"], item["status"], item.get("scope")),
                         ("From now on, keep every session under 75 minutes.", "commitment", "From now on"))
        self.assertEqual(len(after["items"]), len(self.fixture["items"]) + 1)
        self.assertEqual(self.run_record(["validate"]).stdout.strip(), "RECORD_OK")
        self.assertEqual(self.store()["proposals"][1]["state"], "recorded:%s" % item["id"])

        # The Stop gate's quote check verifies the captured words; a quote the user never said fails.
        self.lines([user(self.fixture["objective"]["quote"])] +
                   [user(old["quote"], n + 1) for n, old in enumerate(self.fixture["items"])] + [user(MESSAGE, 99)])
        checked = self.run_record(["check", "--transcript", self.transcript]).stdout
        self.assertNotIn("UNVERIFIED", checked)
        control = self.run_record(["add", "--quote", "-", "--text", "Caterer", "--status", "commitment"],
                                  stdin="We will hire a caterer named Zorblat.\n")
        self.assertEqual(control.returncode, 0, control.stdout + control.stderr)
        self.assertIn("items[%d].quote: UNVERIFIED" % len(after["items"]),
                      self.run_record(["check", "--transcript", self.transcript]).stdout)

        # Neither a recorded nor a dismissed sentence is proposed again.
        self.assertNotIn(PROPOSED, self.show("From now on, keep every session under 75 minutes.", session="s3"))
        self.assertEqual(self.run_record(["dismiss", "P1"]).returncode, 0)
        self.assertNotIn(PROPOSED, self.show("Let's not book the ropes course yet."))

    def test_proposals_are_shown_once_and_again_after_a_compaction_of_their_session(self):
        self.write(self.fixture)
        self.show(MESSAGE)
        out = self.show("what time does lunch start?")
        self.assertNotIn(PROPOSED, out)
        self.assertNotIn("not yet recorded", out)
        out = self.show(session="s1", source="compact", hook_event_name="SessionStart")
        self.assertIn("shown before the compaction", out)
        self.assertIn('P1 [deferred] "Let\'s not book the ropes course yet."', out)
        self.assertIn("P2 [commitment]", out)
        out = self.show(session="s2", source="compact")
        self.assertNotIn("P1", out)
        self.assertNotIn("shown before", out)

    def test_text_the_user_did_not_type_is_not_proposed(self):
        self.write(self.fixture)
        machine = ("<task-notification>\n<status>completed</status>\nDon't merge until 2026-12-20.\n</task-notification>\n"
                   "> Option A: never use the browser.\n"
                   '<pasted_content id="x">Always deploy on Fridays.</pasted_content>\n'
                   "can you check the log?")
        for prompt in (machine, "Background (from the session that started this one): never use the browser.",
                       "I hit my usage limit while you were working, but it has reset now. Please continue."):
            with self.subTest(prompt=prompt[:30]):
                self.assertNotIn(PROPOSED, self.show(prompt))

    def test_a_correction_names_the_item_it_may_change(self):
        self.write(self.fixture)
        target = next(item for item in self.fixture["items"] if item["status"] in ("commitment", "authorized"))
        out = self.show("Actually, drop the %s." % target["text"].lower())
        self.assertIn("may change %s" % target["id"], out)

    def test_add_takes_words_from_stdin_and_refuses_a_record_it_would_break(self):
        self.write(self.fixture)
        said = "We'll take the community center for this workshop only."
        out = self.run_record(["add", "--quote", "-", "--text", "Community center", "--status", "commitment",
                               "--scope", "this workshop only"], stdin=said + "\n")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["items"][-1]["quote"], said)
        with open(self.record, "rb") as handle:
            before = handle.read()
        out = self.run_record(["add", "--quote", "-", "--text", "x", "--status", "commitment", "--replaces", "NOPE"],
                              stdin="yes\n")
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        with open(self.record, "rb") as handle:
            self.assertEqual(handle.read(), before)
        out = self.run_record(["add", "--quote", "-", "--text", "x"], stdin="yes\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("RECORD_BAD_STATUS", out.stdout)
        out = self.run_record(["add", "--from", "P7", "--text", "x"])
        self.assertEqual(out.returncode, 1)
        self.assertIn("PROPOSAL_NOT_PENDING", out.stdout)

    def test_an_old_proposal_lapses_and_drops_its_words(self):
        self.write(self.fixture)
        self.show(MESSAGE)
        store = self.store()
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=15)).isoformat()
        store["proposals"].append({"id": "P99", "quote": "Never book before noon.", "kind": "rule",
                                   "status": "commitment", "session": "x", "at": old.replace("+00:00", "Z"),
                                   "state": "pending"})
        with open(os.path.join(self.dir, "pending.json"), "w", encoding="utf-8") as handle:
            json.dump(store, handle)
        self.show("Never book before noon on weekdays.", session="s6")
        lapsed = next(row for row in self.store()["proposals"] if row["id"] == "P99")
        self.assertEqual((lapsed["state"], lapsed["quote"]), ("lapsed", None))

    def test_an_unreadable_store_leaves_the_hooks_intact(self):
        self.write(self.fixture)
        with open(os.path.join(self.dir, "pending.json"), "w", encoding="utf-8") as handle:
            handle.write("{not json")
        proc = self.run_record(["show"], {"session_id": "s7", "prompt": "From now on, no talks after 5pm."})
        self.assertEqual(proc.returncode, 0)
        self.assertIn("--- end rumbo record ---", proc.stdout)
        self.assertNotIn(PROPOSED, proc.stdout)
        proc = self.run_record(["pre-write"], {"session_id": "s7", "tool_input": {"file_path": "plan.md"},
                                               "cwd": os.path.dirname(self.dir)})
        self.assertEqual(proc.returncode, 0)
        proc = self.run_record(["pending"])
        self.assertEqual((proc.returncode, proc.stderr.strip()), (2, "PENDING_UNREADABLE"))

    def test_a_record_changed_during_add_is_left_alone(self):
        self.write(self.fixture)
        real = record._read_record_bytes
        calls = []

        def racing(path, *args):
            calls.append(path)
            data = real(path, *args)
            if len(calls) == 2:
                with open(path, "ab") as handle:
                    handle.write(b" ")
                return real(path, *args)
            return data

        record._read_record_bytes = racing
        try:
            item, problem = capture.append_item(
                self.record, lambda document: {"id": "Z1", "text": "t", "quote": "q", "status": "draft"}, record)
        finally:
            record._read_record_bytes = real
        self.assertIsNone(item)
        self.assertEqual(problem[0], 2)
        self.assertIn("RECORD_CHANGED", problem[1])

    def test_a_question_dialog_answer_is_proposed_and_verified(self):
        self.write(self.fixture)
        question = "Which venue should we hold the workshop in?"
        self.lines([
            user(self.fixture["objective"]["quote"]),
            assistant([{"type": "tool_use", "id": "toolu_1", "name": "AskUserQuestion", "input": {"questions": [
                {"question": question, "options": [{"label": "Community center"}, {"label": "Library annex"}]}]}}], 1),
            {"type": "user", "uuid": "c", "toolUseResult": {"answers": {question: "Library annex"}},
             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1",
                                                      "content": "User answered: Library annex"}]}},
            assistant([{"type": "text", "text": "Booked the annex.\n\nShould I keep the 75-minute sessions, or shorten them?"}], 2),
        ])
        out = self.show("Keep them as they are.", session="d1", transcript_path=self.transcript)
        self.assertIn('[commitment] "Library annex" (answers: "Which venue should we hold', out)
        added = self.run_record(["add", "--from", "P1", "--text", "Workshop is in the library annex"])
        self.assertEqual(added.returncode, 0, added.stdout + added.stderr)
        with open(self.transcript, "a", encoding="utf-8") as handle:
            for n, said in enumerate(["Keep them as they are."] + [item["quote"] for item in self.fixture["items"]]):
                handle.write(json.dumps(user(said, 10 + n)) + "\n")
        self.assertNotIn("UNVERIFIED", self.run_record(["check", "--transcript", self.transcript]).stdout)

    def test_a_short_answer_to_a_choice_is_proposed_but_not_a_reply_to_a_request(self):
        self.write(self.fixture)
        self.lines([assistant([{"type": "text", "text": "Draft is ready.\nShould the handout go out by email or on paper?"}])])
        out = self.show("Paper.", session="d2", transcript_path=self.transcript)
        self.assertIn('[commitment] "Paper." (answers: "Should the handout go out', out)
        self.lines([assistant([{"type": "text", "text": "Can you click Sign in on that popup and re-verify?"}])])
        self.assertNotIn(PROPOSED, self.show("Signed in", session="d3", transcript_path=self.transcript))

    def test_without_a_record_nothing_is_captured_or_created(self):
        missing = os.path.join(self.tmp.name, "other", ".rumbo", "record.json")
        out = self.run_record(["show"], {"session_id": "n1", "prompt": "From now on, keep every session under 75 minutes."},
                              record_path=missing).stdout
        self.assertNotIn(PROPOSED, out)
        self.assertFalse(os.path.exists(os.path.dirname(missing)))

    def test_pending_proposals_never_block_a_stop(self):
        self.write({"version": 1, "objective": {"text": "Spring workshop", "quote": GOAL},
                    "items": [{"id": "I1", "text": "Workshop on a Saturday", "quote": "It has to be on a Saturday.",
                               "status": "commitment"}], "checks": []})
        first = "It has to be on a Saturday. Let's not book the caterer yet."
        second = "From now on, send me drafts as PDF. Drop the evening session."
        self.lines([user(GOAL), user(first, 1), user(second, 2)])
        for prompt in (first, second):
            self.show(prompt, session="b1", transcript_path=self.transcript)
        self.assertGreaterEqual([row["state"] for row in self.store()["proposals"]].count("pending"), 2)
        out = self.run_record(["stop-gate"], {"session_id": "b1", "transcript_path": self.transcript,
                                              "stop_hook_active": False, "last_assistant_message": "Done."}).stdout
        self.assertEqual(out, "")

    def test_an_item_written_by_hand_settles_its_proposal(self):
        self.write({"version": 1, "objective": {"text": "Spring workshop", "quote": GOAL}, "items": [], "checks": []})
        self.show("Let's not book the caterer yet.", session="h1")
        document = {"version": 1, "objective": {"text": "Spring workshop", "quote": GOAL}, "checks": [], "items": [
            {"id": "I1", "text": "Caterer on hold", "quote": "Let's not book the caterer yet.", "status": "deferred"}]}
        self.write(document)
        self.show("ok", session="h1")
        self.assertEqual(self.store()["proposals"][0]["state"], "recorded:I1")
        self.assertEqual(self.run_record(["pending"]).stdout.strip(), "No pending proposals.")

    def test_a_transcript_that_is_not_a_file_is_not_read(self):
        if not os.path.exists("/dev/zero"):
            self.skipTest("no /dev/zero here")
        self.write(self.fixture)
        out = self.run_record(["show"], {"session_id": "s1", "prompt": MESSAGE, "transcript_path": "/dev/zero"})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(PROPOSED, out.stdout)

    def test_a_proposal_settled_without_a_record_keeps_no_words(self):
        self.write(self.fixture)
        self.show(MESSAGE)
        store = self.store()
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=15)).isoformat()
        store["proposals"].append({"id": "P98", "quote": "Keep the budget under $5,000 from now on.", "kind": "rule",
                                   "status": "commitment", "scope": "from now on", "values": ["$5,000"],
                                   "answers": "Which budget cap?", "session": "x", "at": old.replace("+00:00", "Z"),
                                   "state": "pending"})
        with open(os.path.join(self.dir, "pending.json"), "w", encoding="utf-8") as handle:
            json.dump(store, handle)
        self.assertNotIn("P98", self.run_record(["pending"]).stdout)
        first = next(row["id"] for row in self.store()["proposals"] if row["state"] == "pending")
        self.assertEqual(self.run_record(["dismiss", first]).returncode, 0)
        settled = {row["id"]: row for row in self.store()["proposals"]}
        self.assertEqual((settled["P98"]["state"], settled[first]["state"]), ("lapsed", "dismissed"))
        for row in (settled["P98"], settled[first]):
            self.assertIsNone(row["quote"])
            self.assertFalse({"scope", "values", "answers"} & set(row), row)
        with open(os.path.join(self.dir, "pending.json"), encoding="utf-8") as handle:
            self.assertNotIn("budget", handle.read())

    def test_add_writes_through_a_linked_record_and_keeps_its_mode(self):
        real = os.path.join(self.tmp.name, "kept-record.json")
        self.write(self.fixture, real)
        os.chmod(real, 0o644)
        os.symlink(real, self.record)
        said = "We'll take the community center for this workshop only."
        out = self.run_record(["add", "--quote", "-", "--text", "Community center", "--status", "commitment"],
                              stdin=said + "\n")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue(os.path.islink(self.record))
        self.assertEqual(os.stat(real).st_mode & 0o777, 0o644)
        with open(real, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["items"][-1]["quote"], said)
        out = self.run_record(["add", "--quote", "-", "--text", "x", "--status", "commitment", "--id", "a b/../c"],
                              stdin="yes\n")
        self.assertEqual(out.returncode, 1)
        self.assertIn("RECORD_BAD_ID", out.stdout)

    def test_a_reversal_of_a_recorded_decision_is_proposed(self):
        fixture = json.loads(json.dumps(self.fixture))
        fixture["items"].append({"id": "I90", "text": "Library for the workshop", "status": "commitment",
                                 "quote": "book the library for the workshop."})
        self.write(fixture)
        self.assertIn("Don't book the library for the workshop.", self.show("Don't book the library for the workshop."))
        fixture["items"][-1].update(status="rejected", quote="Don't book the library.")
        self.write(fixture)
        self.assertIn('"book the library."', self.show("book the library.", session="s9"))

    def test_an_expired_proposal_cannot_be_added(self):
        self.write(self.fixture)
        self.show(MESSAGE)
        store = self.store()
        old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=15)).isoformat()
        for row in store["proposals"]:
            row["at"] = old.replace("+00:00", "Z")
        with open(os.path.join(self.dir, "pending.json"), "w", encoding="utf-8") as handle:
            json.dump(store, handle)
        out = self.run_record(["add", "--from", "P1", "--text", "x"])
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("PROPOSAL_NOT_PENDING", out.stdout)
        row = next(r for r in self.store()["proposals"] if r["id"] == "P1")
        self.assertEqual((row["state"], row["quote"]), ("lapsed", None))

    def test_the_same_pick_for_two_questions_is_two_decisions(self):
        self.write(self.fixture)

        def ask(n, question):
            return [assistant([{"type": "tool_use", "id": "toolu_%d" % n, "name": "AskUserQuestion", "input": {
                        "questions": [{"question": question, "options": [{"label": "Yes"}, {"label": "No"}]}]}}], n),
                    {"type": "user", "uuid": "a%d" % n, "toolUseResult": {"answers": {question: "Yes"}},
                     "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_%d" % n,
                                                              "content": "User answered: Yes"}]}}]
        self.lines([user(self.fixture["objective"]["quote"])] + ask(1, "Should we book the library?"))
        out = self.show("Thanks.", session="d5", transcript_path=self.transcript)
        self.assertIn('"Yes" (answers: "Should we book the library?', out)
        added = self.run_record(["add", "--from", "P1", "--text", "Book the library"])
        self.assertEqual(added.returncode, 0, added.stdout + added.stderr)
        with open(self.transcript, "a", encoding="utf-8") as handle:
            for entry in ask(2, "Should we hire the caterer?"):
                handle.write(json.dumps(entry) + "\n")
        out = self.show("Great.", session="d5", transcript_path=self.transcript)
        self.assertIn('"Yes" (answers: "Should we hire the caterer?', out)
        listed = self.run_record(["pending"]).stdout
        self.assertIn('pending [commitment] "Yes" (answers: "Should we hire the caterer?")', listed)

    def test_add_starts_the_items_of_a_record_whose_items_are_null(self):
        self.write({"version": self.fixture["version"], "objective": self.fixture["objective"], "items": None})
        said = "We'll take the community center for this workshop only."
        out = self.run_record(["add", "--quote", "-", "--text", "Community center", "--status", "commitment"],
                              stdin=said + "\n")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["items"][-1]["quote"], said)

    def test_without_capture_beside_it_the_runtime_says_so(self):
        alone = os.path.join(self.tmp.name, "alone")
        os.makedirs(alone)
        shutil.copy(SCRIPT, alone)
        self.write(self.fixture)
        proc = subprocess.run([sys.executable, os.path.join(alone, "record.py"), "pending", "--record", self.record],
                              text=True, capture_output=True, env=self.env, timeout=30)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("CAPTURE_UNAVAILABLE", proc.stderr)
        proc = subprocess.run([sys.executable, os.path.join(alone, "record.py"), "show", "--record", self.record],
                              input=json.dumps({"session_id": "x", "prompt": MESSAGE}), text=True, capture_output=True,
                              env=self.env, timeout=30)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("--- end rumbo record ---", proc.stdout)
        self.assertNotIn(PROPOSED, proc.stdout)


if __name__ == "__main__":
    unittest.main()
