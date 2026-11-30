"""A record that stops following the user's figures is a problem (0.3.45).

In the second session of a long live run (eval case 14), sonnet and haiku never
loaded the skill or ran record.py. The record and its budget checks stayed as the
first session left them, while the user raised a price, booked a livestream and
replaced the keynote. The checks passed, haiku's final budget kept the old prices,
and the gate had nothing to say. Now, once two of a session's messages give amounts
that no item in the record holds, the Stop gate says so.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402

OBJECTIVE = "Help me plan Riverside Data Day."
BUDGET = "The board's total is $10,500 and day-two lunch is $14 per person."
OVERFLOW = "The library can add 10 overflow seats in the lobby with a video feed, for $300. What would that do?"
LUNCH = "The caterer says day-two lunch goes up to $16 per person."
RESTATED = "Ugh. What could we cut to get under $10,500?"


def document(items=None):
    if items is None:
        items = [{"id": "I1", "text": "Budget", "quote": BUDGET, "status": "commitment"}]
    return {"version": 1, "objective": {"text": "Riverside Data Day", "quote": OBJECTIVE}, "items": items,
            "checks": []}


class RecordBehindTests(unittest.TestCase):
    def test_two_messages_with_amounts_the_record_does_not_hold(self):
        line = record.record_behind_line(document(), [OBJECTIVE, BUDGET, OVERFLOW, LUNCH])
        self.assertEqual(line, (
            "record: BEHIND: 2 of the user's messages this session give amounts that no item in the record holds, "
            "among them $300 in \"The library can add 10 overflow seats in the lobby with a video feed, for $300. "
            "What would that do?\"; $16 in \"The caterer says day-two lunch goes up to $16 per person.\". Record "
            "what the user decided, proposed or asked in them, with their exact words (see the commitments skill), "
            "and update the checks they change; an item that quotes a message settles it"))
        self.assertEqual(record._problem_key(line), "record BEHIND")

    def test_one_such_message_is_not_yet_a_record_falling_behind(self):
        self.assertIsNone(record.record_behind_line(document(), [OBJECTIVE, BUDGET, LUNCH]))

    def test_amounts_the_record_holds_do_not_count(self):
        # A restated cap is in the record already, wherever it was quoted.
        self.assertIsNone(record.record_behind_line(document(), [BUDGET, RESTATED, LUNCH]))
        # So is a value in a rejected or replaced item's words: the record has followed it.
        items = [{"id": "I1", "text": "Budget", "quote": BUDGET, "status": "commitment"},
                 {"id": "I2", "text": "Overflow", "quote": "for $300", "status": "rejected"}]
        self.assertIsNone(record.record_behind_line(document(items), [OVERFLOW, LUNCH]))

    def test_a_message_an_item_quotes_has_been_followed(self):
        items = document()["items"] + [{"id": "I2", "text": "Lunch", "quote": "day-two lunch goes up to $16",
                                         "status": "commitment"}]
        self.assertIsNone(record.record_behind_line(document(items), [OVERFLOW, LUNCH]))

    def test_numbers_without_a_currency_sign_and_free_do_not_count(self):
        messages = ["We expect 120 people over 2 days.", "The library is $0 to book.", LUNCH]
        self.assertIsNone(record.record_behind_line(document(), messages))

    def test_an_amount_is_read_with_its_scale_as_a_quote_holds_it(self):
        # Review of 0.3.45: "$1.5k" was read as 1.5 here and as 1500 in the record.
        items = [{"id": "I1", "text": "Budget", "quote": "Our total budget is $10,500 and the venue is $1.5k.",
                  "status": "commitment"}]
        self.assertIsNone(record.record_behind_line(document(items), ["Can we stay under $10.5k?",
                                                                      "Is the venue still $1.5k?"]))
        line = record.record_behind_line(document(items), ["Catering is $2.5k.", "A stage is $1.2 million?"])
        self.assertIn("$2.5k in", line)
        self.assertIn("$1.2 million in", line)

    def test_amounts_in_code_are_no_prices(self):
        # Review of 0.3.45: shell and regex arguments read as money.
        code = ["Run awk '{print $1}' on the file", "Use sed s/a/$2/ please", "Try `echo $3` first",
                "```\nprintf '%s' \"$4\"\n```", "my script takes $1 as the input and $2 as output"]
        self.assertIsNone(record.record_behind_line(document(), code))
        # A fence that crosses the cut is still code.
        fence = "x " * 9700 + "```\nawk '{print $1}'; echo $2 $3\n" + "y " * 1000 + "```"
        self.assertIsNone(record.record_behind_line(document(), [fence, LUNCH]))
        # A slash before a price is still a price, one digit or two; so is a price in quotes,
        # and a one-digit price in a message about the plan.
        line = record.record_behind_line(document(), ["Lunch is $9/$8 for day one/day two.", LUNCH])
        self.assertIn("$9, $8 in", line)
        line = record.record_behind_line(document(), ["The caterer wrote: \u201c$16 per person from now on\u201d",
                                                      'The venue said "$300 for the lobby"'])
        self.assertIn('$16 in "The caterer wrote: "$16 per person from now on""', line)
        self.assertIn("$300 in", line)
        self.assertIn("$5 in", record.record_behind_line(document(), ["Coffee goes to $5 per person.", LUNCH]))

    def test_a_short_quote_ties_no_message_but_the_objective_does(self):
        # Review of 0.3.45: an item quoting "Yes" made every message with "Yes" followed.
        items = document()["items"] + [{"id": "I2", "text": "Approved", "quote": "Yes", "status": "commitment"}]
        self.assertIsNotNone(record.record_behind_line(document(items), ["Yes, but the caterer is now $16 per person",
                                                                         "Yes, and add the $300 livestream"]))
        # The objective's quote ties the message it came from.
        self.assertIsNone(record.record_behind_line(document(), [OBJECTIVE + " Venue $2,000, catering $3,000.",
                                                                 "Parking was $12."]))

    def test_the_excerpt_is_around_the_amount(self):
        long = "x " * 150 + "and the hall wants $450 for cleaning, payable on the day. " + "y " * 40
        line = record.record_behind_line(document(), [long, LUNCH])
        self.assertIn("$450 in \"\u2026", line)
        self.assertIn("and the hall wants $450 for cleaning", line)

    def test_a_record_without_items_has_its_own_nudge(self):
        self.assertIsNone(record.record_behind_line(document([]), [OVERFLOW, LUNCH]))

    def test_the_line_shows_the_last_three_and_reads_a_long_message_only_so_far(self):
        messages = ["Option %d costs $%d." % (n, 100 + n) for n in range(5)]
        line = record.record_behind_line(document(), messages)
        self.assertIn("5 of the user's messages", line)
        self.assertNotIn("$101", line)
        self.assertIn("$102 in \"Option 2 costs $102.\"; $103", line)
        late = "x " * record.BEHIND_READ + "$999"
        self.assertIsNone(record.record_behind_line(document(), [late, LUNCH]))


class RecordBehindGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(os.path.join(project, ".rumbo"))
        self.record = os.path.join(project, ".rumbo", "record.json")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        self.said([OBJECTIVE, BUDGET])

    def tearDown(self):
        self.tmp.cleanup()

    def said(self, texts):
        with open(self.transcript, "a", encoding="utf-8") as handle:
            for text in texts:
                handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")

    def write(self, doc):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)

    def stop(self, chained=False):
        payload = {"session_id": "s1", "transcript_path": self.transcript, "stop_hook_active": chained,
                   "last_assistant_message": "Here is the update."}
        proc = subprocess.run([sys.executable, SCRIPT, "stop-gate", "--record", self.record],
                              input=json.dumps(payload), text=True, capture_output=True, env=self.env, timeout=10)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        return json.loads(proc.stdout)["reason"] if proc.stdout.strip() else None

    def test_the_gate_blocks_until_the_record_follows(self):
        self.write(document())
        self.said([OVERFLOW])
        self.assertIsNone(self.stop(), "one message is not yet a record falling behind")
        self.said([LUNCH])
        reason = self.stop()
        self.assertTrue(reason.startswith("record: BEHIND: 2 of the user's messages"), reason)
        # Right after that block, the same problem does not block again.
        self.assertIsNone(self.stop(chained=True))
        # The record follows: an item quotes each message.
        self.write(document(document()["items"] + [
            {"id": "I2", "text": "Overflow seats", "quote": "10 overflow seats in the lobby with a video feed, for "
                                                             "$300", "status": "exploring"},
            {"id": "I3", "text": "Day-two lunch", "quote": "day-two lunch goes up to $16 per person",
             "status": "commitment"}]))
        self.assertIsNone(self.stop())

    def test_once_per_lapse(self):
        # Review of 0.3.45: a reply cannot settle it, so repeating it spent the session's
        # blocks. After its block it counts as heard until the record follows.
        self.write(document())
        self.said([OVERFLOW, LUNCH])
        self.assertIn("record: BEHIND", self.stop())
        self.assertIsNone(self.stop())
        self.said(["Swag is $40 each."])
        self.assertIsNone(self.stop(), "a new message with an amount is the same lapse")
        # The record follows, then falls behind again: a new lapse.
        self.write(document(document()["items"] + [
            {"id": "I2", "text": "Overflow seats", "quote": "10 overflow seats in the lobby with a video feed, for "
                                                             "$300", "status": "exploring"},
            {"id": "I3", "text": "Day-two lunch", "quote": "day-two lunch goes up to $16 per person",
             "status": "commitment"},
            {"id": "I4", "text": "Swag", "quote": "Swag is $40 each.", "status": "commitment"}]))
        self.assertIsNone(self.stop())
        self.said(["The livestream crew is $650.", "Badges went up to $4 each."])
        self.assertIn("record: BEHIND: 2 ", self.stop())

    def test_once_named_it_stays_out_of_blocks_for_other_problems(self):
        doc = document()
        self.write(doc)
        self.said([OVERFLOW, LUNCH])
        self.assertIn("record: BEHIND", self.stop())
        doc["checks"] = [{"id": "C1", "kind": "within_budget", "label": "lunch", "amounts": [11000],
                          "total_cap": 10500, "refs": ["I1"]}]
        self.write(doc)
        reason = self.stop()
        self.assertIn("C1: FAIL", reason)
        self.assertNotIn("record: BEHIND", reason)

    def test_a_check_named_record_keeps_its_label(self):
        doc = document()
        doc["checks"] = [{"id": "record", "kind": "within_budget", "label": "catering", "amounts": [11000],
                          "total_cap": 10500, "refs": ["I1"]}]
        self.write(doc)
        self.assertIn("record: FAIL", self.stop())
        self.assertIn("record (catering)", self.stop())

    def test_after_the_sessions_three_blocks_it_still_gets_one(self):
        # An unconfirmed lunch price keeps a problem open through the session's three blocks.
        doc = document()
        doc["checks"] = [{"id": "C1", "kind": "within_budget", "label": "lunch", "amounts": [{"unit": 15,
                          "quantity": 120}], "total_cap": 10500, "refs": ["I1"]}]
        self.write(doc)
        reasons = [self.stop() for _ in range(4)]
        self.assertTrue(all(reasons[:3]), reasons)
        self.assertIsNone(reasons[3])
        self.said([OVERFLOW, LUNCH])
        reason = self.stop()
        self.assertTrue(reason.startswith("record: BEHIND"), reason)
        self.assertNotIn("C1", reason)
        self.assertIsNone(self.stop(), "once named, it has had its block")


if __name__ == "__main__":
    unittest.main()
