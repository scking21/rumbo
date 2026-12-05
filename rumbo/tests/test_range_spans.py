"""A range the user writes states its length (0.3.32).

In a long live run (eval case 14), the user wrote "Move the closing panel to
15:45 to 16:45" and "Both days should run 9:00 to 17:00, with lunch 12-1pm".
The agents' schedule checks had a 60-minute panel and a 60-minute lunch, and
the source check called both unsourced: it read a segment's minutes only from
a duration such as "60 minutes" or "an hour". Told by the Stop gate to ask the
user to confirm its assumptions, one agent asked "Is 60 minutes right?" about
the user's own 15:45 to 16:45. A reply's range already named its span; a
quote's range now sources it too. A segment between two of the user's times
that no single range joins stays the agent's calculation, and the block now
asks for a calculation to be called one, not confirmed.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402

FRAME = "Let's go with Harbor Hall. Both days should run 9:00 to 17:00, with lunch 12-1pm."
PANEL = "Right, the hall closes at 5. Move the closing panel to 15:45 to 16:45."


def document(quote, **check):
    return {"version": 1, "objective": {"text": "Conference", "quote": "Help me plan the conference."},
            "items": [{"id": "I1", "text": "The user's words", "quote": quote, "status": "commitment"}],
            "checks": [dict({"id": "C1", "kind": "fits_window", "refs": ["I1"]}, **check)]}


def unsourced(quote, start, segments, end):
    record_ = document(quote, start=start, segments_min=segments, end=end)
    return [label for label, _reading, _value in record._unsourced(record_, record_["checks"][0])]


class QuotedRangeTests(unittest.TestCase):
    def test_a_range_the_user_wrote_sources_its_length(self):
        cases = (
            (PANEL, 60),
            (FRAME, 60),
            (FRAME, 480),
            ("Each day the room is ours 2-4pm.", 120),
            ("The party runs 9pm to 1am.", 240),
            ("Talks 9:20–10:35, then coffee.", 75),
            ("Registration 8:30 to 9:00.", 30),
            ("Lunch from 12:30 until 13:30.", 60),
        )
        for quote, minutes in cases:
            with self.subTest(quote=quote, minutes=minutes):
                self.assertTrue(record._is_minutes_sourced(minutes, quote))

    def test_a_range_that_is_not_two_clock_times_sources_no_length(self):
        cases = (
            ("The conference is June 3-5.", 120),
            ("We work 9 to 5.", 480),
            ("The hike takes 3-5 hours.", 120),
            ("Groups of 30-50 people.", 20),
            ("Sizes 2-4.", 120),
            ("Donations of $2-4pm.", 120),
        )
        for quote, minutes in cases:
            with self.subTest(quote=quote, minutes=minutes):
                self.assertFalse(record._is_minutes_sourced(minutes, quote))

    def test_words_after_the_end_give_its_half(self):
        # Review of 0.3.32: "in the morning" after the end was ignored, and the
        # shorter reading of "9:00pm to 10:00" sourced an invented 60 minutes.
        for quote in ("The shift runs 9:00pm to 10:00 in the morning.", "The shift runs 9:00pm to 10:00a."):
            with self.subTest(quote=quote):
                self.assertEqual(record._range_spans(quote), {780})
                self.assertTrue(record._is_minutes_sourced(780, quote))
                self.assertFalse(record._is_minutes_sourced(60, quote))
        self.assertEqual(record._range_spans("Doors 9:00am to 10:00 in the morning."), {60})
        self.assertEqual(record._range_spans("The bar runs 9:00pm to 1:00p."), {960})
        shift = document("The shift runs 9:00pm to 10:00 in the morning.", start="21:00", segments_min=[60],
                         end="10:00", end_next_day=True)
        self.assertEqual([label for label, _r, _v in record._unsourced(shift, shift["checks"][0])], ["segments_min 60"])

    def test_a_range_is_read_within_one_line(self):
        # A check's quotes are joined by line breaks, so two quotes never make one range.
        self.assertFalse(record._is_minutes_sourced(60, "Lunch starts at 12:00\nto 13:00 is free time"))
        self.assertTrue(record._is_minutes_sourced(60, "Lunch starts at 12:00 to 13:00\nis free time"))

    def test_the_users_times_source_the_segments_between_them(self):
        # 0.3.49: the lunch is the user's range, and their 9:00 start, 12-1pm lunch
        # and 17:00 end break the day into a 180-minute morning and a 240-minute
        # afternoon. Through 0.3.48 these were the agent's calculation, and live
        # sessions told the user "the 3- and 4-hour blocks are my calculation" on
        # turn after turn. A break the agent adds (10:30) is still its own.
        self.assertEqual(unsourced(FRAME, "09:00", [180, 60, 240], "17:00"), [])
        self.assertEqual(unsourced(FRAME, "09:00", [90, 90, 60, 240], "17:00"),
                         ["segments_min 90", "segments_min 90"])
        self.assertEqual(unsourced(PANEL, "15:45", [60], "17:00"), ["end 17:00"])

    def test_a_span_sources_a_segment_wherever_the_check_puts_it(self):
        # As a stated duration does: the panel's 60 minutes are the user's even
        # where the agent proposes another start, which stays the agent's.
        self.assertEqual(unsourced(PANEL, "16:00", [60], "17:00"), ["start 16:00", "end 17:00"])

    def test_the_block_asks_for_a_calculation_to_be_called_one_not_confirmed(self):
        self.assertIn("ask about one only if the user's answer would change the plan", record.CONFLICT_TAIL)
        self.assertIn("call a value you worked out from the user's own values your calculation, saying from which, "
                      "and never ask them to confirm a value they gave", record.CONFLICT_TAIL)
        frame = document(FRAME, start="09:00", segments_min=[90, 90, 60, 240], end="17:00")
        self.assertEqual(record.stated_checks(frame, "Both days run 9:00 to 17:00 with lunch 12-1pm."), set())
        reply = "The two 90-minute morning sessions are my calculation, from your 9:00 start and your 12-1pm lunch."
        self.assertEqual(record.stated_checks(frame, reply), {"C1"})


class StartEndRangeTests(unittest.TestCase):
    """One thing's start and end in two clauses state its length too (0.3.49).

    Eval 14's user wrote "On day two, start the panel at 9:30 and end it at
    11:00" and "start the lab at 13:30, ending at 16:00". A live haiku session
    then called the 90-minute panel "my calculation from 9:30 and 11:00" and
    asked the user to confirm it.
    """

    def test_a_start_and_end_of_one_thing_span_its_minutes(self):
        cases = {"On day two, start the panel at 9:30 and end it at 11:00.": 90,
                 "Then move day-two lunch to 12:30 to 1:30 and start the lab at 13:30, ending at 16:00.": 150,
                 "It begins at 9 and finishes at 10:30am.": 90,
                 "start the day at 9:00 and finish at 17:00": 480,
                 "Registration starts at 8:30am, then ends at 9am": 30}
        for text, minutes in cases.items():
            self.assertIn(minutes, record._range_spans(text), text)
            self.assertTrue(record._is_minutes_sourced(minutes, text), text)

    def test_times_joined_by_other_words_stay_a_calculation(self):
        for text in ("Starts at 9:00, then the lunch at 12:00", "start at 9:00 and end the keynote at 11:00",
                     "start at $9:00 and end at 10:00", "start at 9 and end at 5",
                     "The start is at 9:30. End it at 11:00."):
            self.assertEqual(record._range_spans(text), set(), text)

    def test_the_eval_quote_sources_the_panel_check(self):
        quote = "Right, doors can't open before 9. On day two, start the panel at 9:30 and end it at 11:00."
        doc = document(quote, label="day two panel", start="09:30", segments_min=[90], end="11:00")
        labels = [label for label, _reading, _value in record._unsourced(doc, doc["checks"][0])]
        self.assertNotIn("segments_min 90", labels)


if __name__ == "__main__":
    unittest.main()
