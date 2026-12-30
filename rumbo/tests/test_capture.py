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

    def test_bound_mode_recovers_the_actual_id_in_both_orders(self):
        head = "Keep this task in the background"
        full = head + " without opening windows or sending messages."
        for order in (("A", "B"), ("B", "A")):
            for replaced in (None, "A", "B"):
                with self.subTest(order=order, replaced=replaced):
                    items = [dict(id=i, quote=head, scope={"A": "draft", "B": "index"}[i],
                                  text="Review locally", status="commitment") for i in order]
                    if replaced:
                        items.append(dict(id="C", quote="Change mode.", status="commitment",
                                          text="Change mode", replaces=[replaced]))
                    self.write(dict(version=1, objective={"text": "Review", "quote": "Review"}, items=items, checks=[]))
                    row = dict(id="P1", quote=full, kind="adopt", status="commitment", scope="draft",
                               state="recorded:A", session=capture.session_digest("s1"),
                               at=datetime.datetime.now(datetime.timezone.utc).isoformat())
                    self.write(dict(version=1, next=2, proposals=[row], dismissed=[]),
                               os.path.join(self.dir, "pending.json"))
                    self.assertEqual(self.run_record(["validate"]).stdout.strip(), "RECORD_OK")
                    compact = self.show(source="compact")
                    expected = "recorded:A" if replaced == "A" else "pending"
                    self.assertEqual(self.store()["proposals"], [dict(row, state=expected)])
                    self.assertEqual(full in compact, expected == "pending")

    def test_bound_mode_exact_settlement_respects_scope(self):
        full = "Keep this task in the background without uploading the report today."
        a = dict(id="A", quote=full, scope="today", status="commitment")
        b = dict(a, id="B", scope="next month")
        for items in ([a, b], [b, a], [b], [a, b, dict(id="C", quote="Change mode.", replaces=["A"])]):
            with self.subTest(items=items):
                doc = dict(items=items)
                row = dict(quote=full, kind="constraint", status="commitment", scope="today", state="pending")
                covered = len(items) == 2
                self.assertEqual(capture.settle(dict(proposals=[row]), doc, record), covered)
                self.assertEqual(row["state"], "recorded:A" if covered else "pending")
                self.assertEqual([r["quote"] for r in capture.candidates(full, doc, record)], [] if covered else [full])

    def test_bound_mode_explicit_negative_conjunctions_keep_the_complete_quote(self):
        for head, tail in (("Keep this task in the background", ", and do not upload the report."),
                           ("Let the review run in the background", " and don't publish the summary."),
                           ("Please keep that job running in the background", " — and never contact reviewers."),
                           ("Keep the check in the background", ": do not open windows or send messages."),
                           ("Keep this task in the background", "; and don’t send notifications."),
                           ("Keep this task in the background", ", and do not upload files and never share links.")):
            full = head + tail
            with self.subTest(full=full):
                doc = dict(items=[dict(id="A", quote=head, status="commitment")])
                rows = capture.candidates(full, doc, record)
                self.assertEqual(rows, [dict(quote=full, kind="constraint", status="commitment")])
                store = dict(proposals=[dict(rows[0], state="pending")])
                self.assertFalse(capture.settle(store, doc, record))
                doc["items"][0]["quote"] = full
                self.assertTrue(capture.settle(store, doc, record))

    def test_bound_mode_rejects_positive_mixed_and_reported_conjunctions(self):
        head = "Keep this task in the background"
        full = head + ", and do not upload the report."
        for prompt in (head + ", and upload the report.", head + " and you may publish.",
                       head + ", and do not upload it and send a message.", head + ", and do not not upload it.",
                       head + " — and open the preview.", head + ", and never share unless approved.",
                       head + "; and you may publish.", "Example: " + head + "; and you may publish.",
                       '"' + head + '; and you may upload it."',
                       full[:-1] + "?", "Example: " + full, '"' + full + '"', "> " + full,
                       "<pasted_content>" + full + "</pasted_content>"):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.candidates(prompt, {}, record, asked="Which mode should we keep?"), [])
        self.assertEqual(capture.classify("Keep this label."), ("adopt", "commitment"))
        self.assertEqual(capture.classify("Do not " + full), ("reject", "rejected"))

    def test_quiet_scope_captures_complete_restrictions_in_either_order(self):
        for head, tail in (("Keep this task in the background", " without opening windows or sending messages."),
                           ("Keep this task in the background", " without uploading the report."),
                           ("Let this review run in the background", " without indexing drafts and syncing files."),
                           ("Please keep that job running in the background", " without printing or archiving logs."),
                           ("No foreground actions", ", but do not export the catalog."),
                           ("Keep the check in the background", " without restarting or without deleting files."),
                           ("Let the review run in the background", ", don't export logs or contact reviewers."),
                           ("Continue in the background", " without sharing the summary.")):
            full = head + tail
            with self.subTest(full=full):
                item = dict(id="I1", quote=head, status="commitment")
                doc = dict(items=[item])
                for existing in ({}, doc):
                    rows = capture.candidates(full, existing, record)
                    self.assertEqual([(r["quote"], r["kind"], r["status"]) for r in rows],
                                     [(full, "constraint", "commitment")])
                store = {"proposals": [dict(rows[0], state="pending")]}
                self.assertFalse(capture.settle(store, doc, record))
                item["quote"] = full
                self.assertEqual(capture.candidates(full, doc, record), [])
                self.assertTrue(capture.settle(store, doc, record))
                self.assertEqual(store["proposals"][0]["state"], "recorded:I1")

    def test_quiet_scope_migration_does_not_depend_on_current_grammar(self):
        head = "Keep this task in the background"
        for tail in (" without opening windows or sending messages.", " without uploading the report.",
                     " unless the operator intervenes."):
            with self.subTest(tail=tail):
                row = dict(quote=head + tail, kind="adopt", status="commitment", state="pending")
                doc = dict(items=[dict(id="I1", quote=head, status="commitment")])
                self.assertFalse(capture.settle(dict(proposals=[row]), doc, record))
                self.assertEqual(row["state"], "pending")

    def test_quiet_scope_needs_a_current_matching_commitment(self):
        full = "Keep this task in the background without sending messages."
        item = dict(id="I1", quote=full, status="commitment")
        for items in ([dict(item, quote="Example: " + full)], [dict(item, status="rejected")],
                      [dict(item, status="authorized")], [dict(item, quote=full.replace("task", "job"))],
                      [item, dict(id="I2", status="commitment", replaces=["I1"], quote="Use local mode.")]):
            with self.subTest(items=items):
                doc = dict(items=items)
                self.assertEqual([r["quote"] for r in capture.candidates(full, doc, record)], [full])
                row = dict(quote=full, kind="constraint", status="commitment", state="pending")
                self.assertFalse(capture.settle(dict(proposals=[row]), doc, record))

    def test_quiet_scope_compaction_preserves_the_whole_proposal_only(self):
        head = "Keep this task in the background"
        full = head + " without opening windows or sending messages."
        doc = dict(version=1, objective={"text": "Review", "quote": "Review"}, items=[], checks=[])
        self.write(doc)
        self.assertIn(full, self.show(full))
        doc["items"] = [dict(id="I1", quote=head + " without opening windows", status="commitment", text="Mode")]
        self.write(doc)
        self.assertIn(full, self.show(source="compact"))
        self.assertNotIn(full, self.show(source="compact", session="other"))
        self.assertNotIn(PROPOSED, self.show(full))
        self.assertEqual([(r["quote"], r["state"]) for r in self.store()["proposals"]], [(full, "pending")])
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), doc)

    def test_quiet_scope_recovers_partial_legacy_binding_without_reviving_dismissals(self):
        head = "Keep this task in the background"
        full = head + " without uploading the report."
        self.write(dict(version=1, objective={"text": "Review", "quote": "Review"}, checks=[],
                        items=[dict(id="I1", quote=head, status="commitment", text="Mode")]))
        row = dict(id="P1", quote=full, kind="adopt", status="commitment", state="recorded:I1",
                   session=capture.session_digest("s1"), at=datetime.datetime.now(datetime.timezone.utc).isoformat())
        expired = dict(row, id="P2", at="2000-01-01T00:00:00Z")
        dismissed = dict(row, id="P3", state="dismissed", quote=None)
        exact = dict(row, id="P4", quote=head)
        self.write(dict(version=1, next=5, proposals=[row, expired, dismissed, exact], dismissed=[]),
                   os.path.join(self.dir, "pending.json"))
        self.assertIn(full, self.show(source="compact"))
        self.assertEqual([r["state"] for r in self.store()["proposals"]],
                         ["pending", "lapsed", "dismissed", "recorded:I1"])
        self.assertIsNone(self.store()["proposals"][1]["quote"])

    def test_quiet_scope_dedupes_within_the_current_session(self):
        self.write(self.fixture)
        full = "Keep this task in the background without sending messages."
        self.assertIn(PROPOSED, self.show(full))
        self.assertNotIn(PROPOSED, self.show(full))
        self.assertNotIn(full, self.show(session="s2", source="compact"))
        self.assertIn(PROPOSED, self.show(full, session="s2"))
        self.assertIn(full, self.show(session="s2", source="compact"))

    def test_quiet_scope_ambiguous_or_external_text_is_not_a_choice(self):
        head = "Keep this task in the background"
        full = head + " without uploading the report."
        for prompt in (head + " without opening windows or send messages.",
                       head + " without uploading the report unless approved.",
                       head + " without uploading, then publish it.",
                       head + " without not uploading.", head + " without uploading it?",
                       head + " without uploading it but you may publish.",
                       head + ", do not upload the report, send a message.",
                       head + ", never publish it and send a message.",
                       "They said you may " + full,
                       "They said to " + full, '"' + full + '"', "> " + full,
                       "<pasted_content>" + full + "</pasted_content>", "<wake>" + full + "</wake>"):
            with self.subTest(prompt=prompt):
                self.assertEqual(capture.candidates(prompt, {}, record, asked="Which mode should we keep?"), [])
        self.assertEqual(capture.classify("Do not " + full), ("reject", "rejected"))
        self.assertEqual(capture.classify("Keep this logo in the background."), ("adopt", "commitment"))

    def test_limited_work_mode_needs_the_full_quote_in_both_orders(self):
        for head in ("Keep this task in the background", "Let the check run in the background",
                     "Continue in the background"):
            with self.subTest(head=head):
                full = head + " without opening any windows."
                item = dict(id="I1", quote=head, text="Mode", status="commitment")
                doc = dict(items=[item])
                proposals = capture.candidates(full, doc, record)
                self.assertEqual([(row["quote"], row["kind"], row["status"]) for row in proposals],
                                 [(full, "constraint", "commitment")])
                store = {"proposals": [dict(proposals[0], state="pending")]}
                self.assertFalse(capture.settle(store, doc, record))
                self.assertEqual(store["proposals"][0]["state"], "pending")
                item["quote"] = full
                self.assertTrue(capture.settle(store, doc, record))
                self.assertEqual(capture.candidates(full, doc, record), [])

    def test_limited_work_mode_still_pending_after_upgrade(self):
        head = "Keep this task in the background"
        full = head + " without opening any windows."
        old = dict(quote=full, kind="adopt", status="commitment", state="pending")
        self.assertFalse(capture.settle({"proposals": [old]}, {"items": [dict(id="I1", quote=head)]}, record))
        self.assertEqual(old["state"], "pending")

    def test_limited_work_mode_ignores_quoted_or_ambiguous_extensions(self):
        for sentence in ("Keep this task in the background without notifications.",
                         "Let the check run in the background, but do not open a window.",
                         "Keep the review running in the background without sending messages."):
            self.assertEqual(capture.classify(sentence), ("constraint", "commitment"))
        for sentence in ('"Keep this task in the background without opening any windows."',
                         "Keep this task in the background without opening any windows?",
                         "They said to keep this task in the background without opening windows.",
                         "Keep this task in the background without not opening any windows.",
                         "Keep this task in the background without opening windows, then send a message.",
                         "Let the check run in the background unless you need to contact someone."):
            self.assertIsNone(capture.classify(sentence))
        self.assertEqual(capture.classify("Do not keep this task in the background without opening windows."),
                         ("reject", "rejected"))
        self.assertEqual(capture.classify("Keep this button."), ("adopt", "commitment"))

    def test_stricter_continuation_survives_a_shorter_recorded_quote(self):
        original = "Continue in the background"
        updated = original + " without opening any windows."
        item = dict(id="I1", text="Work mode", status="commitment", quote=original)
        doc = dict(version=1, objective={"text": "Review", "quote": "Review"}, items=[item], checks=[])
        self.write(doc)
        self.assertIn('[commitment] "' + updated + '"', self.show(updated))
        self.assertIn(updated, self.show(source="compact", hook_event_name="SessionStart"))
        self.assertEqual(self.store()["proposals"][0]["state"], "pending")
        item["quote"] = updated
        self.write(doc)
        self.assertNotIn(PROPOSED, self.show(updated, session="new-session"))
        self.assertEqual(self.store()["proposals"][0]["state"], "recorded:I1")

    def test_shorter_quote_never_settles_a_pending_restriction(self):
        prompt = "Keep going in the background without notifications."
        row = dict(quote=prompt, kind="constraint", status="commitment", state="pending")
        store = {"proposals": [row]}
        item = dict(id="I1", quote="Keep going in the background")
        self.assertFalse(capture.settle(store, {"items": [item]}, record))
        item["quote"] = prompt
        self.assertTrue(capture.settle(store, {"items": [item]}, record))

    def test_background_limits_are_constraints_with_no_automatic_authority(self):
        self.write(self.fixture)
        with open(self.record, "rb") as handle:
            before = handle.read()
        for index, sentence in enumerate(("Keep this task in the background.",
                                          "Please keep the review running in the background.",
                                          "Keep this work in the background!",
                                          "Let the check run in the background.",
                                          "No foreground checks.", "No foreground UI.", "No foreground actions.")):
            with self.subTest(sentence=sentence):
                self.assertEqual(capture.classify(sentence), ("constraint", "commitment"))
                out = self.show(sentence, session="mode-%d" % index)
                self.assertIn('[commitment] "' + sentence + '"', out)
                self.assertNotIn("[authorized]", out)
                proposal = next(row for row in self.store()["proposals"] if row["quote"] == sentence)
                self.assertEqual((proposal["kind"], proposal["status"]), ("constraint", "commitment"))
        with open(self.record, "rb") as handle:
            self.assertEqual(handle.read(), before)

    def test_background_limits_do_not_override_questions_quotes_or_rejection(self):
        self.write(self.fixture)
        for prompt in ("Keep this task in the background?", "Should we let the check run in the background?",
                       "No foreground checks?", "Yesterday we let the check run in the background.",
                       "The reviewer said no foreground actions.", '"Keep this task in the background."',
                       "> No foreground checks.", "<pasted_content>No foreground UI.</pasted_content>",
                       "Please continue from where you left off. No foreground checks.",
                       "No foreground color.", "Let the image fade into the background."):
            with self.subTest(prompt=prompt):
                self.assertNotIn(PROPOSED, self.show(prompt))
        for sentence in ("Stop working in the background.", "Do not keep this task in the background."):
            self.assertEqual(capture.classify(sentence), ("reject", "rejected"))
        for sentence in ("Keep this button.", "Keep this button in the background."):
            self.assertEqual(capture.classify(sentence), ("adopt", "commitment"))

    def test_resume_with_a_new_limit_is_a_proposal_never_blanket_authority(self):
        self.write(self.fixture)
        for sentence in ("Continue in the background without sending messages.",
                         "Please keep going, but do not upload the draft.",
                         "Resume only after the review passes.", "Carry on, don’t publish."):
            with self.subTest(sentence=sentence):
                out = self.show(sentence)
                self.assertIn('[commitment] "' + sentence + '"', out)
                self.assertNotIn("[authorized]", out)
        for prompt in ("Go on.", "Try again.", "Please continue.", "Thanks, no more.",
                       "Continue only after approval?", "> Continue only after approval.",
                       "<pasted_content>Resume without making calls.</pasted_content>"):
            with self.subTest(prompt=prompt):
                self.assertNotIn(PROPOSED, self.show(prompt))
        with open(self.record, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), self.fixture)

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

    def test_short_decisions_are_proposed_and_sign_offs_are_not(self):
        """The labelled short turns in fixtures/short-turns.tsv: 24 of 75 decisions and 12 of 105 other turns
        were proposed before 0.3.86."""
        empty = {"objective": {"text": "x", "quote": "zzzz"}, "items": [], "checks": []}
        found, false, decisions = [], [], 0
        with open(os.path.join(ROOT, "tests", "fixtures", "short-turns.tsv"), encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("#"):
                    continue
                label, text, *asked = line.rstrip("\n").split("\t")
                proposed = capture.candidates(text, empty, record, (), asked[0] if asked else None)
                decisions += label == "D"
                if proposed:
                    (found if label == "D" else false).append(text)
        self.assertEqual(decisions, 75)
        self.assertGreaterEqual(len(found), 64)
        self.assertLessEqual(len(false), 1, false)

    def test_a_sign_off_does_not_hide_a_decision_after_it(self):
        self.assertIsNone(capture.classify("Let's leave it there for tonight."))
        self.assertIsNone(capture.classify("OK, let's pick this up again on Monday."))
        self.assertEqual(capture.classify("Let's stop here for today, but don't merge the branch yet."),
                         ("defer", "deferred"))
        # A time alone is no goodbye: these leave or move the work.
        self.assertEqual(capture.classify("Let's leave it for now.")[1], "commitment")
        self.assertEqual(capture.classify("Leave the legend there."), ("adopt", "commitment"))

    def test_a_title_does_not_end_a_sentence(self):
        self.assertEqual(capture.typed_sentences("Thanks. Let's book Dr. Okafor for May. Ask Mrs. Lee, e.g. by mail.", record),
                         ["Thanks.", "Let's book Dr. Okafor for May.", "Ask Mrs. Lee, e.g. by mail."])

    def test_dismiss_says_what_it_dismissed(self):
        self.write(self.fixture)
        self.show("Let's not book the ropes course yet.")
        done = self.run_record(["dismiss", "P1", "P9"])
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout, 'DISMISSED P1 "Let\'s not book the ropes course yet.": it will not be '
                                      'proposed again\nPROPOSAL_NOT_PENDING: P9\n')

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

    def test_a_dialog_answer_survives_a_prompt_that_holds_a_capsule(self):
        question = "Which venue?"
        prompt = 'Go on.\n{"rumbo_capsule": 1, "record": {}}\nThanks.'
        entries = [
            assistant([{"type": "tool_use", "id": "toolu_1", "name": "AskUserQuestion",
                        "input": {"questions": [{"question": question}]}}]),
            {"type": "user", "toolUseResult": {"answers": {question: "Library annex"}},
             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "x"}]}},
            user(prompt)]
        self.assertEqual(capture.dialog_answers(entries, record, prompt), [(question, "Library annex")])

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



class UnsureTests(unittest.TestCase):
    """Sentences with a word that rules often have, which no pattern reads, are put to the agent."""

    def lines(self, prompt, items=()):
        import record as R
        record = {"version": 1, "objective": {"text": "g", "quote": "g"}, "items": list(items), "checks": []}
        rows = capture.candidates(prompt, record, R)
        return capture._unsure(prompt, record, R, rows)

    def test_what_is_put_to_the_agent(self):
        rule = "Dates like 29 Dec in everything I read, please."
        self.assertEqual(self.lines("Good. " + rule), [rule])
        self.assertEqual(self.lines("Good. " + rule, [{"id": "I1", "status": "commitment", "text": "x", "quote": rule}]), [])
        for other in ("Why does it print everything twice?", "Fix the crash.", "Standard library only."):
            self.assertEqual(self.lines(other), [], other)

    def test_never_waiting_is_not_putting_off(self):
        self.assertNotEqual((capture.classify("I run these from cron, so nothing may ever wait for input.") or ("",))[0], "defer")
        self.assertEqual(capture.classify("The export has to wait for the beta.")[0], "defer")


if __name__ == "__main__":
    unittest.main()
