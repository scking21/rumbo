"""Only words someone typed count as the user's, and a write is held only for the undecided items it is about.

Replayed against the 36 real interventions saved on 0.3.65: the planning count
fired on dates inside task notifications, shell output, subagent hand-backs and
scratch-workspace paths; EARLIER_APPROVAL fired on a session brief that another
session's agent wrote; and the NOT DECIDED hold fired on worklog, code,
changelog and CSV writes that named nothing of the undecided item.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402

NOTE = ("<task-notification>\n<task-id>b1</task-id>\n<output-file>/tmp/scratch-2026-10-12-50b847/b1.output"
        "</output-file>\n<status>completed</status>\n</task-notification>")
SHELL = ("<bash-input>git log --since 2026-10-01</bash-input><bash-stdout>commit a1 2026-10-02 10:15</bash-stdout>"
         "<bash-stderr></bash-stderr>")
HANDBACK = '<agent-message from="a1">Wrote notes for the 2026-10-31 run; budget $40</agent-message>'
BRIEF = "Background (from the session that started this one):\nThe user decided the June 4 offsite. Plan it."


def run(command, record_path, payload, env):
    proc = subprocess.run([sys.executable, SCRIPT, command, "--record", record_path], input=json.dumps(payload),
                          text=True, capture_output=True, env=env, timeout=10)
    assert (proc.returncode, proc.stderr) == (0, ""), (proc.returncode, proc.stderr)
    return proc.stdout


class TypedTextTests(unittest.TestCase):
    def test_blocks_nobody_typed_are_dropped_wherever_they_sit(self):
        for text in (NOTE, SHELL, HANDBACK, "<system-reminder>scratch-2026-10-13</system-reminder>",
                     '<cross-session-message from="x">budget $900</cross-session-message>',
                     "<command-message>plan</command-message> <command-name>/plan</command-name>"):
            with self.subTest(text=text[:30]):
                self.assertEqual(record._typed_text(text), "")
        mixed = record._typed_text("ok " + NOTE + " then book the hall for June 4")
        self.assertNotIn("2026", mixed)
        self.assertIn("then book the hall for June 4", mixed)

    def test_a_slash_commands_arguments_and_pasted_text_still_count(self):
        command = "<command-name>/plan</command-name> <command-args>offsite on June 4 for $3,000</command-args>"
        self.assertIn("June 4 for $3,000", record._typed_text(command))
        pasted = '<pasted_content id="p1">Doors 6:30, dinner 7:15</pasted_content> can you plan this?'
        self.assertEqual(record._typed_text(pasted), pasted)

    def test_a_block_that_never_closes_stays(self):
        text = "<task-notification> the budget is $900"
        self.assertEqual(record._typed_text(text), text)

    def test_a_closing_tag_closes_the_nearest_opening_of_its_tag(self):
        typed = "why do you print <system-reminder> text? Plan the offsite June 4 for $3,000."
        self.assertEqual(record._typed_text(typed + " <system-reminder>hook</system-reminder>"), typed)
        nested = "<task-notification>a <task-notification>b</task-notification> 2026-10-12</task-notification> ok"
        self.assertEqual(record._typed_text(nested), "ok")
        self.assertEqual(record._typed_text("<bash-input>ls</bash-input> keep </bash-input> June 4"),
                         "keep </bash-input> June 4")

    def test_a_session_brief_counts_for_nothing(self):
        self.assertEqual(record._typed_text(BRIEF), "")
        self.assertEqual(record._typed_text("  \n" + BRIEF), "")

    def test_many_openings_without_a_close_stay_fast(self):
        text = "<bash-input> 2026-10-12 <task-notification> " * 20000
        start = time.perf_counter()
        self.assertEqual(record._typed_text(text), text.strip())
        self.assertLess(time.perf_counter() - start, 2.0)


class PlanningCountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.record = os.path.join(self.tmp.name, "project", ".rumbo", "record.json")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))

    def tearDown(self):
        self.tmp.cleanup()

    def show(self, prompt, session="s1"):
        return run("show", self.record, {"prompt": prompt, "session_id": session}, self.env)

    def stop(self, session="s1"):
        out = run("stop-gate", self.record, {"session_id": session}, self.env)
        return json.loads(out)["reason"] if out.strip() else None

    def test_notifications_shell_output_and_hand_backs_do_not_make_a_session_planning(self):
        for prompt in (NOTE, SHELL, HANDBACK, BRIEF, "<system-reminder>scratch-2026-11-02</system-reminder>fix the build"):
            with self.subTest(prompt=prompt[:30]):
                self.assertEqual(self.show(prompt), "")
        self.assertIsNone(self.stop())

    def test_typed_planning_prompts_still_nudge_and_enforce_once(self):
        self.assertIn("no decision record yet", self.show(NOTE + "\nPlan the offsite on June 4 with a $3,000 budget"))
        self.show("Book the venue by May 20")
        self.assertIn("no decision record", self.stop())
        self.assertIsNone(self.stop())

    def test_an_empty_record_is_nudged_only_after_typed_planning_prompts(self):
        os.makedirs(os.path.dirname(self.record))
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Offsite", "quote": "Plan the offsite"}, "items": [],
                       "checks": []}, handle)
        transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                     "message": {"role": "user", "content": "Plan the offsite"}}) + "\n")
        for session, prompts in (("machine", (NOTE, SHELL, HANDBACK)),
                                 ("typed", ("Plan the offsite on June 4", "Book it by May 20"))):
            for prompt in prompts:
                self.show(prompt, session)
            out = run("stop-gate", self.record, {"session_id": session, "transcript_path": transcript}, self.env)
            with self.subTest(session=session):
                self.assertEqual(bool(out.strip()), session == "typed")


class SessionBriefTests(unittest.TestCase):
    def messages(self, *entries):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                for entry in entries:
                    handle.write(json.dumps(entry) + "\n")
            return record.user_messages(path)

    @staticmethod
    def entry(text, **fields):
        return dict({"type": "user", "message": {"role": "user", "content": text}}, **fields)

    def test_a_turn_the_app_wrote_is_not_the_users(self):
        said = "Keep the budget at $900."
        self.assertEqual(self.messages(self.entry("Please continue from where you left off.",
                                                  turnOrigin="host_synthetic", promptSource="sdk"),
                                       self.entry(BRIEF, turnOrigin="host_synthetic"),
                                       self.entry(said, origin={"kind": "human"}, turnOrigin="human")), [said])

    def test_an_older_session_brief_without_a_mark_is_not_the_users(self):
        self.assertEqual(self.messages(self.entry(BRIEF, turnOrigin="sdk", promptSource="sdk"),
                                       self.entry("Book it.")), ["Book it."])

    def test_a_brief_that_a_cloud_session_marks_human_is_not_the_users(self):
        # The labels a Claude cloud session gave its first message on 2026-12-23.
        self.assertEqual(self.messages(self.entry(BRIEF, origin={"kind": "human"}, turnOrigin="human"),
                                       self.entry("Book it.", origin={"kind": "human"}, turnOrigin="human")), ["Book it."])

    def test_brief_wording_inside_a_users_message_stays(self):
        said = "Why does it say this?\n" + BRIEF
        self.assertEqual(self.messages(self.entry(said, origin={"kind": "human"})), [said])


class RelevantHoldTests(unittest.TestCase):
    ITEMS = [{"id": "I1", "text": "Release calendar: freeze 2027-03-12, tag and publish 2027-03-15",
              "quote": "Freeze on 2027-03-12 and tag on 2027-03-15, if QA agrees.", "status": "uncertain"},
             {"id": "I2", "text": "Colored output deferred", "quote": "Hold off on colored output for now.",
              "status": "deferred"},
             {"id": "I3", "text": "Venue: the community center", "quote": "The community center at $900 maybe.",
              "status": "uncertain"}]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = os.path.join(self.tmp.name, "project")
        self.record = os.path.join(self.project, ".rumbo", "record.json")
        os.makedirs(os.path.dirname(self.record))
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        self.write_record(self.ITEMS)

    def tearDown(self):
        self.tmp.cleanup()

    def write_record(self, items):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Release", "quote": "Ship the release."}, "items": items,
                       "checks": []}, handle)

    def pre_write(self, tool_input, session="s1", tool="Write"):
        tool_input = dict({"file_path": os.path.join(self.project, "notes.md")}, **tool_input)
        out = run("pre-write", self.record, {"session_id": session, "cwd": self.project, "tool_name": tool,
                                              "tool_input": tool_input}, self.env)
        if not out.strip():
            return None
        spec = json.loads(out)["hookSpecificOutput"]
        return spec.get("permissionDecisionReason") or spec.get("additionalContext")

    def held_ids(self, reason):
        return sorted(line.split()[2] for line in (reason or "").splitlines() if line.startswith("NOT DECIDED "))

    def test_a_write_that_states_an_undecided_value_is_held_for_that_item_only(self):
        self.assertEqual(self.held_ids(self.pre_write({"content": "Tag and publish: **2027-03-15** (decided)."})), ["I1"])

    def test_a_write_about_none_of_the_items_passes_and_leaves_them_unshown(self):
        self.assertIsNone(self.pre_write({"content": "def parse(handle):\n    return handle.readline()\n"}))
        self.assertIsNone(self.pre_write({"content": "- Fixed the config path.\n"}, tool="Edit"))
        self.assertEqual(self.held_ids(self.pre_write({"content": "We go with the community center."})), ["I3"])

    def test_an_id_or_two_of_the_items_words_in_a_row_tie_a_write_to_it(self):
        self.assertEqual(self.held_ids(self.pre_write({"content": "I2 is still to do."}, session="a")), ["I2"])
        self.assertEqual(self.held_ids(self.pre_write({"content": "Adds colored output."}, session="b")), ["I2"])
        self.assertIsNone(self.pre_write({"content": "Colored text in output."}, session="c"))
        self.assertIsNone(self.pre_write({"content": "PI2 and I21 and xI2"}, session="d"))

    def test_an_amount_or_date_matches_only_whole(self):
        self.assertIsNone(self.pre_write({"content": "Budget $9000 total, frozen 2027-03-125."}, session="a"))
        self.assertEqual(self.held_ids(self.pre_write({"content": "Hall at $ 900."}, session="b")), ["I3"])

    def test_values_compare_in_one_form(self):
        self.assertEqual(record._item_values("$3,000 and $900.00 at 6pm, 6:30 a.m., 12am or 18:00 and 06:05"),
                         {"$3000", "$900", "18:00", "6:30", "0:00", "6:05"})
        self.assertEqual(self.held_ids(self.pre_write({"content": "Venue: $900.00, paid."}, session="a")), ["I3"])
        self.assertIsNone(self.pre_write({"content": "Venue: $900.50, paid."}, session="b"))

    def test_an_id_joined_to_other_text_names_its_item(self):
        self.assertTrue({"I9", "I10", "budget-cap"} <= record._item_names("Closed I9-I10; see item_I9, the budget-cap."))
        self.assertEqual(self.held_ids(self.pre_write({"content": "Notes on I3-next."}, session="c")), ["I3"])

    def test_an_edit_is_judged_by_its_new_text(self):
        self.assertIsNone(self.pre_write({"old_string": "freeze 2027-03-12", "new_string": "freeze later"}, tool="Edit"))
        edits = [{"old_string": "x", "new_string": "freeze 2027-03-12"}]
        self.assertEqual(self.held_ids(self.pre_write({"edits": edits}, tool="MultiEdit")), ["I1"])

    def test_an_item_past_the_display_cap_is_shown_once_too(self):
        # Review finding on PR 110: the ninth item's key was dropped at the next unrelated write.
        self.write_record([{"id": "I%d" % n, "text": "Idea number %d" % n, "quote": "maybe idea %d" % n,
                            "status": "exploring"} for n in range(1, 10)])
        self.assertEqual(self.held_ids(self.pre_write({"content": "I9 is open"})), ["I9"])
        self.assertIsNone(self.pre_write({"content": "def parse(): pass"}))
        self.assertIsNone(self.pre_write({"content": "I9 is open"}))

    def test_a_large_write_against_many_items_is_read_once(self):
        # Searching the text again for each item took 14 seconds here, past the hook's 10 second timeout.
        items = [{"id": "I%d" % n, "text": "Option %d for the venue at $%d on 2027-04-%02d" % (n, n * 7, n % 28 + 1),
                  "quote": "maybe venue %d" % n, "status": "uncertain"} for n in range(300)]
        written = ("venue notes $12,345 on 2027-05-01 at 9:30 and June 4 " * 20000)[:1000000] + " I7"
        start = time.perf_counter()
        lines = record.undecided_item_lines({"items": items}, written)
        self.assertLess(time.perf_counter() - start, 3.0)
        self.assertEqual(lines[0], "NOT DECIDED I7 [uncertain]: Option 7 for the venue at $49 on 2027-04-08")

    def test_without_written_text_every_undecided_item_is_listed(self):
        self.assertEqual(self.held_ids(self.pre_write({})), ["I1", "I2", "I3"])

    def test_an_item_shown_once_is_not_news_again_until_it_leaves_and_comes_back(self):
        self.assertEqual(self.held_ids(self.pre_write({"content": "Tag 2027-03-15."})), ["I1"])
        self.assertIsNone(self.pre_write({"content": "def parse(): pass"}))
        self.assertIsNone(self.pre_write({"content": "Tag 2027-03-15 again."}))
        self.write_record([dict(self.ITEMS[0], status="commitment")] + self.ITEMS[1:])
        self.assertIsNone(self.pre_write({"content": "Tag 2027-03-15."}))
        self.write_record(self.ITEMS)
        self.assertEqual(self.held_ids(self.pre_write({"content": "Tag 2027-03-15."})), ["I1"])


if __name__ == "__main__":
    unittest.main()
