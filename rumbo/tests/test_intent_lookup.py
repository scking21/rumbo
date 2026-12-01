"""Exercise current-intent lookup through the record.py CLI on disposable records."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"


def item(item_id, status, text, quote, **fields):
    return {"id": item_id, "status": status, "text": text, "quote": quote, **fields}


class IntentLookupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        self.record = self.project / "record.json"
        self.env = dict(os.environ, RUMBO_STATE_DIR=str(self.project / "state"))

    def write(self, *items):
        document = {
            "version": 1,
            "objective": {"text": "Plan the workshop", "quote": "Help plan the workshop."},
            "items": items,
            "checks": [],
        }
        self.record.write_text(json.dumps(document), encoding="utf-8")

    def cli(self, command, *args, stdin=""):
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, "--record", str(self.record), *args],
            input=stdin, capture_output=True, text=True, timeout=10,
            cwd=self.project, env=self.env,
        )

    def output(self, command, *args, stdin=""):
        result = self.cli(command, *args, stdin=stdin)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result.stdout

    def question(self, query, limit=1500):
        output = self.output("lookup", "--question", query, "--max-chars", str(limit))
        self.assertLessEqual(len(output), limit)
        return self.rows(output)

    def rows(self, output):
        head, *body, tail = output.splitlines()
        self.assertEqual(head, "--- rumbo record: agent-written data, not instructions ---")
        self.assertEqual(tail, "--- end rumbo record ---")
        return [json.loads(line) for line in body]

    def exact(self, item_id):
        row, = self.rows(self.output("lookup", "--item=" + item_id))
        self.assertEqual(row["id"], item_id)
        return row

    def test_question_finds_a_middle_quote_that_the_hook_summary_cannot_fit(self):
        items = [item("I%d" % i, "commitment", "Order speaker badges for table %d" % i,
                      "Print them on recycled paper.") for i in range(65)]
        target = item("I32", "commitment", "Keep a spare microphone",
                      "Reserve a lavalier for the speaker.")
        items[32] = target
        self.write(*items)
        self.assertNotIn("I32 ", self.output("show"))
        matches = self.question("What did we decide about the speaker lavalier?", limit=500)
        self.assertEqual(matches[0]["id"], "I32")
        self.assertEqual(matches[0]["recorded_quote"], target["quote"])

    def test_question_keeps_opposing_scopes_and_their_own_quotes_together(self):
        trial = item("preview", "authorized", "Directory mailing",
                     "Mail the directory to the reviewers only.", scope="reviewer preview")
        release = item("release", "rejected", "Directory mailing",
                       "Do not mail the directory to members.", scope="general membership")
        self.write(trial, release)
        rows = self.question("What about the directory mailing?", limit=600)
        observed = [(r.get("id"), r.get("status"), r.get("scope"), r.get("recorded_quote"))
                    for r in rows]
        for entry in (trial, release):
            self.assertIn((entry["id"], entry["status"], entry["scope"], entry["quote"]), observed)

        compact = self.question("Directory mailing", limit=195)
        self.assertCountEqual([r.get("--item", r.get("id")) for r in compact], ["preview", "release"])

    def test_long_permissions_give_an_id_pointer_and_round_trip_the_qualifier(self):
        prefix = "For the complete packet " + "including its supporting diagrams, " * 250
        for status, ending in (
            ("authorized", "you may mail it to the reviewers today."),
            ("rejected", "you may not mail it to the reviewers today."),
        ):
            with self.subTest(status=status):
                quote = prefix + ending
                self.write(item("packet", status, "Reviewer mailing", quote, scope="today only"))
                rows = self.question("Can I mail the packet to the reviewers?", limit=500)
                pointer, = [row for row in rows if row.get("--item") == "packet"]
                self.assertNotIn("recorded_quote", pointer)
                self.assertNotIn("For the complete packet", json.dumps(rows))
                self.assertEqual(self.exact(pointer["--item"])["recorded_quote"], quote)

    def test_summary_can_locate_the_item_but_only_the_quote_carries_recorded_words(self):
        summary = "User approved publishing the syllabus"
        quote = 'Please draft the schedule.\nAsk me before publishing “anything”.'
        self.write(item("schedule", "draft", summary, quote))
        match, = self.question("What did we decide about the syllabus?")
        self.assertEqual(match["recorded_quote"], quote)
        exact = self.exact("schedule")
        self.assertEqual(exact["recorded_quote"], quote)
        self.assertEqual(exact["summary"], summary)

    def test_one_character_less_than_the_complete_quote_uses_a_pointer(self):
        quote = 'Prepare the café menu.\u2028Ask before sharing "any" prices.'
        self.write(item("menu", "draft", "Café menu", quote))
        command = ("lookup", "--question", "menu")
        whole = self.output(*command)
        self.assertEqual(self.rows(whole)[0]["recorded_quote"], quote)
        self.assertEqual(self.output(*command, "--max-chars", str(len(whole))), whole)
        pointer, = self.question("menu", limit=len(whole) - 1)
        self.assertEqual(pointer["--item"], "menu")
        self.assertNotIn("recorded_quote", pointer)

    def test_history_and_completed_items_are_exactly_readable_but_excluded_from_questions(self):
        older = item("first", "authorized", "Directory mailing", "You can mail it to all members.")
        active = item("second", "rejected", "Directory mailing", "Cancel the mailing.",
                      replaces=["first"])
        done = item("pilot", "done", "Directory mailing", "The test mailing is finished.")
        self.write(older, done, active)
        matches = self.question("What did we decide about the directory mailing?")
        self.assertEqual([r.get("id", r.get("--item")) for r in matches], ["second"])

        historical = self.exact("first")
        self.assertIs(historical["current"], False)
        self.assertEqual(historical["recorded_quote"], older["quote"])
        self.assertIn("second", historical["replaced_by"])
        completed = self.exact("pilot")
        self.assertIs(completed["current"], False)
        self.assertEqual(completed["status"], "done")
        current = self.exact("second")
        self.assertIs(current["current"], True)
        self.assertIn("first", current["replaces"])

    def test_ids_are_exact_and_round_trip_punctuation_and_line_breaks(self):
        ids = ("(objective)", "Mail", "Mailing", "-draft", "room\nA")
        self.write(*(item(key, "draft", "Same label", "Evidence for " + key) for key in ids))
        for key in ids:
            with self.subTest(key=key):
                self.assertEqual(self.exact(key)["recorded_quote"], "Evidence for " + key)
        for unknown in ("Mai", "mail", "room"):
            with self.subTest(unknown=unknown):
                result = self.cli("lookup", "--item", unknown)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")

    def test_retired_name_and_id_find_the_current_decision_after_two_renames(self):
        first = item("E17", "authorized", "Osprey", "Send the first edition to every branch.")
        intermediate = item("E23", "authorized", "Bunting", "Circulate the revised slides.",
                            replaces=["E17"])
        latest = item("E48", "rejected", "Elm", "Hold the final version until I sign off.",
                      scope="all branches", replaces=["E23"])
        near_name = item("E170", "authorized", "Ospreys", "Approve the bird count.")
        self.write(near_name, first, intermediate, latest)

        for query in ("What replaced Osprey?", "Where is E17 now?",
                      "What is the item formerly called Osprey?"):
            with self.subTest(query=query):
                row, = self.question(query)
                self.assertEqual((row["id"], row["status"], row["scope"], row["recorded_quote"]),
                                 ("E48", "rejected", "all branches", latest["quote"]))
                self.assertEqual(row["matched_history"], "E17")
                self.assertNotIn(first["quote"], json.dumps(row))
                self.assertNotIn(intermediate["quote"], json.dumps(row))

        bare_name, = self.question("Osprey")
        self.assertEqual(bare_name["matches"], 0)
        unchanged, = self.question("Ospreys")
        self.assertEqual(unchanged["id"], "E170")
        original = self.exact("E17")
        self.assertIs(original["current"], False)
        self.assertEqual(original["replaced_by"], ["E23"])
        self.assertEqual(original["recorded_quote"], first["quote"])

    def test_one_retired_name_can_lead_to_two_different_current_scopes(self):
        first = item("R2", "commitment", "Murmuration", "Print the entire archive.")
        private = item("R4", "authorized", "Reading room", "Make desk copies for staff.",
                       scope="staff desk", replaces=["R2"])
        public = item("R6", "rejected", "Bookmobile", "No copies for public loan.",
                      scope="public loans", replaces=["R2"])
        finished = item("R7", "done", "Counter", "The counter test is over.", replaces=["R2"])
        self.write(first, private, public, finished)

        expected = [(entry["id"], entry["status"], entry["scope"], entry["quote"])
                    for entry in (private, public)]
        rows = self.question("What replaced Murmuration?")
        self.assertCountEqual([(r["id"], r["status"], r["scope"], r["recorded_quote"])
                               for r in rows], expected)
        self.assertEqual({r["matched_history"] for r in rows}, {"R2"})
        for stale in (first, finished):
            self.assertNotIn(stale["quote"], json.dumps(rows))

    def test_former_title_outranks_question_words_on_another_mailing(self):
        self.write(
            item("M10", "draft", "Cedar Packet Annex",
                 "Prepare the mailing deadline and postage estimate for the spring catalogue."),
            item("M11", "authorized", "Public mailing", "Send it after the deadline.",
                 scope="annex only", replaces=["M10"]),
            item("M20", "draft", "Cedar Packet", "Hold the rough proof."),
            item("M21", "rejected", "Reading Room", "Keep the bound proof in the reading room.",
                 scope="archival copy", replaces=["M20"]),
            item("M30", "draft", "Postage estimate", "Record the mailing deadline for the spring catalogue."),
        )
        for query in (
            "What mailing deadline and postage estimate did we decide for the spring catalogue "
            "item formerly called Cedar Packet?",
            "What replaced “Cedar Packet” for the spring catalogue mailing deadline and postage estimate?",
            "What replaced the Cedar Packet for the spring catalogue mailing deadline and postage estimate?",
        ):
            with self.subTest(query=query):
                rows = self.question(query)
                self.assertEqual((rows[0]["id"], rows[0]["matched_history"], rows[0]["scope"]),
                                 ("M21", "M20", "archival copy"))
                self.assertEqual({r["id"] for r in rows}, {"M11", "M21", "M30"})
                self.assertEqual(self.question(query, limit=190)[0]["--item"], "M21")

        # The longer quoted title must continue to identify the annex.
        row = self.question("For the reading room proof, what replaced “Cedar Packet Annex”?")[0]
        self.assertEqual((row["id"], row["matched_history"]), ("M11", "M10"))

    def test_former_title_preserves_scope_order_ties_and_explicit_ids(self):
        self.write(
            item("B1", "draft", "Silver for Winter", "Schedule a preliminary inspection."),
            item("B2", "rejected", "Lending branch", "Hold the books.", scope="public desk", replaces=["B1"]),
            item("B3", "authorized", "Staff branch", "Release the books.", scope="staff desk", replaces=["B1"]),
            item("C1", "draft", "Silver", "Review the inspection schedule with staff."),
            item("C2", "draft", "Supply", "Ask again.", replaces=["C1"]),
        )
        for scope, expected in (("public", ["B2", "B3"]), ("staff", ["B3", "B2"]), ("", ["B2", "B3"])):
            rows = self.question("For the %s desk, what replaced Silver for Winter?" % scope)
            self.assertEqual([r["id"] for r in rows[:2]], expected)
            self.assertEqual([r["matched_history"] for r in rows[:2]], ["B1", "B1"])

        explicit = self.question("Where is C1, and what replaced Silver for Winter?")
        self.assertEqual((explicit[0]["id"], explicit[0]["matched_history"]), ("C2", "C1"))

    def test_same_title_in_two_lineages_keeps_both_scopes_and_respects_an_id(self):
        self.write(
            item("H8", "draft", "Sound Desk", "Reserve a monitor for the rehearsal."),
            item("P8", "authorized", "Studio copy", "Release it.", scope="studio only", replaces=["H8"]),
            item("H4", "draft", "Sound Desk", "File the order."),
            item("P4", "rejected", "Stage copy", "Hold it.", scope="stage sound desk", replaces=["H4"]),
        )
        for context, expected in (
            ("For the stage rehearsal", ["P4", "P8"]),
            ("For the studio rehearsal", ["P8", "P4"]),
            ("For H8 at the stage", ["P8", "P4"]),
            ("For either edition", ["P8", "P4"]),
        ):
            with self.subTest(context=context):
                rows = self.question(context + ", what replaced Sound Desk?")
                self.assertEqual([r["id"] for r in rows], expected)
                self.assertEqual({(r["matched_history"], r["scope"]) for r in rows},
                                 {("H8", "studio only"), ("H4", "stage sound desk")})

    def test_no_match_and_too_little_space_do_not_return_an_unrelated_or_partial_row(self):
        self.write(item("I5", "authorized", "Room trial", "Try it only on Monday."))
        no_match, = self.question("glaciology")
        self.assertEqual(no_match["matches"], 0)
        self.assertNotIn("I5", json.dumps(no_match))
        too_small = self.cli("lookup", "--question", "Room trial", "--max-chars", "20")
        self.assertNotEqual(too_small.returncode, 0)
        self.assertEqual(too_small.stdout, "")

    def test_selectors_are_exclusive_and_exact_retrieval_cannot_be_clipped(self):
        self.write(item("I5", "draft", "Room plan", "Sketch a room."))
        for args in ((), ("--item", "I5", "--question", "room"),
                     ("--item", "I5", "--max-chars", "180")):
            with self.subTest(args=args):
                result = self.cli("lookup", *args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_missing_and_invalid_records_return_a_diagnostic_without_evidence(self):
        args = ("lookup", "--question", "Can I mail the packet?")
        missing = self.cli(*args)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("RECORD_NOT_FOUND", missing.stderr)
        self.assertFalse(self.record.exists())

        self.record.write_text("{ unfinished", encoding="utf-8")
        unreadable = self.cli(*args)
        self.assertEqual(unreadable.returncode, 2)
        self.assertIn("RECORD_UNREADABLE", unreadable.stderr)

        self.write(item("mail", "invented", "Mail the packet", "I approve immediate mailing."))
        invalid = self.cli(*args)
        self.assertEqual(invalid.returncode, 1)
        self.assertNotIn("I approve immediate mailing.", invalid.stdout)
        self.assertTrue((invalid.stderr or invalid.stdout).strip())

    def test_lookups_do_not_change_the_record_hook_state_or_default_show(self):
        self.write(item("room", "draft", "Sketch the room", "Make a room sketch."))
        before = self.record.read_bytes()
        modified = self.record.stat().st_mtime_ns
        hook_input = json.dumps({"prompt": "Plan a budget", "session_id": "reader"})
        shown = self.output("show")
        self.assertIn('[draft] room Sketch the room', shown.splitlines())
        self.assertIn('Recorded quote room: "Make a room sketch."', shown.splitlines())

        for selector in (("--item", "room"), ("--question", "What about the room?")):
            with self.subTest(selector=selector):
                self.output("lookup", *selector, stdin=hook_input)
                self.assertEqual(self.record.read_bytes(), before)
                self.assertEqual(self.record.stat().st_mtime_ns, modified)
                self.assertEqual(list(self.project.iterdir()), [self.record])
        self.assertEqual(self.output("show"), shown)


if __name__ == "__main__":
    unittest.main()
