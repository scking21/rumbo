import os
import sys
import unittest

import quiet_activity_log  # noqa: F401

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import record  # noqa: E402


class ClauseBreakTest(unittest.TestCase):
    """", so" and ", but" start a new clause, so a negation before them does not negate the quote
    (live run 2026-12-23: "I'm not deep in this code, so settle what you can yourself" was UNVERIFIED)."""

    def found(self, quote, message):
        return record._quote_in(record._fold(quote), record._fold(message))

    def test_so_and_but_start_a_new_clause(self):
        self.assertTrue(self.found("settle what you can yourself",
                                   "I'm not deep in this code, so settle what you can yourself."))
        self.assertTrue(self.found("book the lodge", "Don't book the hotel, but book the lodge."))

    def test_a_negation_in_the_same_clause_still_counts(self):
        self.assertFalse(self.found("spend $900", "Do not spend $900."))
        self.assertFalse(self.found("book the hotel", "Please don't book the hotel, so we stay flexible."))
        self.assertFalse(self.found("book the hotel", "We do not, as I said, book the hotel."))


if __name__ == "__main__":
    unittest.main()
