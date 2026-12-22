"""Branches found by the mutants 0.3.30's sample left out.

0.3.30 ran 918 of record.py's mutants. This file pins what the other 1,054 found
alive against 0.3.30's tests: the readers' edges at the start and end of a text,
scales and signs, clock edges, two ISO dates in one quote, and validation and
hook branches that were right but untested. Each input here reads differently on
at least one surviving mutant, and the expected reading is the SPEC's.
"""
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import quiet_activity_log  # noqa: F401
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
SPEC = importlib.util.spec_from_file_location("branches_more_record", SCRIPT)
record = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(record)


def numbers(text, money=False):
    return sorted(record._sourced_numbers(text, record.MONEY_EXCLUDED_UNIT if money else None))


def validate(check):
    return record.validate_record({"version": 1, "objective": {"text": "x", "quote": "x"}, "items": [], "checks": [check]})


class NumberWordTests(unittest.TestCase):
    """_word_numbers: an article, "and" and a ten at the edges of a number."""

    def test_a_hundred_at_the_end_and_a_trailing_and(self):
        self.assertEqual(numbers("about a hundred"), [Decimal(100)])
        self.assertEqual(numbers("five hundred and"), [Decimal(500)])
        self.assertEqual(numbers("a hundred and fifty"), [Decimal(150)])

    def test_two_tens_in_a_row_are_two_numbers(self):
        self.assertEqual(numbers("two twenty-person rooms"), [Decimal(2), Decimal(20)])
        self.assertTrue(record._is_money_sourced(20, "two twenty-dollar tickets"))
        self.assertEqual(numbers("two two-hour sessions"), [Decimal(2)])


class FractionAndDecimalTests(unittest.TestCase):
    """_after_fraction_prefix, _after_decimal_word and previous_word at the edges of a text."""

    def test_after_a_spelled_point(self):
        self.assertEqual(numbers("two-point-five minutes"), [])

    def test_a_fraction_before_a_spaced_currency_sign(self):
        self.assertFalse(record._is_money_sourced(600, "half of $ 600"))

    def test_a_percent_sign_that_ends_the_text_is_no_fraction_of_its_first_number(self):
        self.assertTrue(record._is_money_sourced(600, "600 is the cap, plus 10%"))

    def test_a_slash_with_no_number_before_it_makes_no_fraction(self):
        self.assertEqual(numbers("20 / 2"), [Decimal(2), Decimal(20)])

    def test_th_without_a_number_is_no_ordinal(self):
        self.assertTrue(record._is_money_sourced(1200, "th 1,200"))

    def test_an_ordinal_fraction_that_opens_the_text(self):
        self.assertFalse(record._is_number_sourced(1000000, "a twelfth of a million"))
        self.assertFalse(record._is_money_sourced(1000, "a billionth of $1000"))


class ScaleAndSignTests(unittest.TestCase):
    """_read_numbers: the bn scale, and which dashes are signs."""

    def test_bn_is_a_billion(self):
        self.assertEqual(numbers("$3bn"), [Decimal(3000000000)])
        self.assertTrue(record._is_money_sourced(1200000000, "£1.2bn"))

    def test_a_dash_between_numbers_is_a_range_not_a_sign(self):
        self.assertEqual(numbers("Sizes 2-4"), [Decimal(2), Decimal(4)])
        self.assertEqual(numbers("5 - 9 people"), [Decimal(5), Decimal(9)])
        self.assertEqual(numbers("Groups of 5 - 9 people"), [Decimal(5), Decimal(9)])

    def test_a_sign_that_opens_the_text_before_a_spelled_number(self):
        self.assertEqual(numbers("-twenty dollars of credit"), [Decimal(-20)])
        self.assertEqual(numbers("-£fifty credit"), [Decimal(-50)])


class DateMoneyTests(unittest.TestCase):
    """_read_numbers and _day_of_date: every part of every ISO date, and a month that opens the text."""

    def test_more_than_one_iso_date(self):
        self.assertFalse(record._is_money_sourced(10, "Due 2026-12-20, which is after 2026-01-10."))
        self.assertEqual(numbers("Pick 2026-03-01 or 2026-03-08 or 2026-03-15; budget 600", money=True), [Decimal(600)])

    def test_a_date_that_opens_the_text(self):
        self.assertFalse(record._is_money_sourced(2025, "2025-03-10 is the date; budget 600."))
        self.assertFalse(record._is_money_sourced(20, "March 20 works."))
        self.assertFalse(record._is_money_sourced(29, "Feb 29"))


class ClockEdgeTests(unittest.TestCase):
    """_sourced_times and _range_starts: twelve o'clock, an hour no clock has, and a range end's am or pm."""

    def test_twelve_and_the_hours_no_twelve_hour_clock_has(self):
        self.assertTrue(record._is_time_sourced("12:30", "Lunch 12:30pm."))
        self.assertTrue(record._is_time_sourced("12:00", "Lunch 12:00pm."))
        self.assertFalse(record._is_time_sourced("00:00", "Doors at 0am"))
        self.assertFalse(record._is_time_sourced("13:00", "Ends 13pm"))

    def test_a_range_start_takes_one_half_when_the_end_has_its(self):
        self.assertFalse(record._is_time_sourced("02:00", "Runs 2-4.30pm."))
        self.assertFalse(record._is_time_sourced("01:00", "Runs 13-15:30."))

    def test_a_signed_fraction_of_an_hour(self):
        self.assertFalse(record._is_minutes_sourced(30, "- half an hour"))


class ReplyRangeTests(unittest.TestCase):
    """_range_spans: a reply's range may start with a bare hour, as a quote's may."""

    def test_a_bare_start(self):
        for line, spans in (("Workshop 2-4pm.", {120}), ("Workshop 9-10:30.", {90}), ("Talk 11-1pm.", {120}),
                            ("Talk 2 to 4pm.", {120}), ("Ages 30-50.", set()), ("$2-4pm", set()), ("Sizes 2-4", set())):
            with self.subTest(line=line):
                self.assertEqual(record._range_spans(line), spans)

    def test_a_reply_that_gives_a_block_as_a_range_states_its_minutes(self):
        window = {"id": "W", "kind": "fits_window", "start": "14:00", "end": "17:00", "segments_min": [120]}
        said = {"version": 1, "objective": {"text": "Plan", "quote": "The room is ours 14:00 to 17:00."}, "items": [],
                "checks": [window]}
        self.assertEqual(record.unsourced_values(said, window), ["segments_min 120"])
        self.assertEqual(record.stated_checks(said, "My assumption: the workshop runs 2-4pm."), {"W"})


class ReplyShortcutTests(unittest.TestCase):
    """_says: the quick tests for a whole hour and for zero."""

    def test_an_evening_hour_and_zero(self):
        self.assertTrue(record._says("time", "21:00", "Doors at 9pm."))
        self.assertTrue(record._says("time", "00:00", "Doors close at 12am."))
        self.assertTrue(record._says("number", 0, "We have zero seats left."))
        self.assertFalse(record._says("number", 0, "We have seats left."))
        self.assertTrue(record._says("number", 1, "We have one seat left."))


class CheckValueTests(unittest.TestCase):
    """_validate_check_values and evaluate_check: what each value may be, and every bad one named."""

    def test_a_missing_date_is_named_once(self):
        self.assertEqual(validate({"id": "D", "kind": "before", "first": "03-20"}),
                         ["checks[0].second: RECORD_MISSING_FIELD: add second as YYYY-MM-DD or MM-DD"])

    def test_amount_entries(self):
        self.assertEqual(validate({"id": "B", "kind": "within_budget", "amounts": [{"unit": 5}], "total_cap": 600}),
                         ['checks[0].amounts[0]: CHECK_BAD_VALUE: use {"unit": N, "quantity": N} with exactly those two keys'])
        self.assertEqual([fault.split(":")[0] for fault in validate(
            {"id": "B", "kind": "within_budget", "amounts": [{"label": "x", "amount": 5}, -1], "total_cap": 600})],
            ["checks[0].amounts[0]", "checks[0].amounts[1]"])
        self.assertEqual(validate({"id": "B", "kind": "within_budget",
                                   "amounts": [{"unit": 0, "quantity": 12}, {"unit": 0.5, "quantity": 0}], "total_cap": 600}), [])
        self.assertEqual(validate({"id": "B", "kind": "within_budget", "amounts": [{"unit": -1, "quantity": 2}], "total_cap": 600}),
                         ["checks[0].amounts[0].unit: CHECK_BAD_VALUE: use a non-negative number, or [lowest, highest] "
                          "when the user gave a range"])

    def test_half_a_year_after_names_the_year_question(self):
        self.assertEqual(record.evaluate_check({"id": "D", "kind": "before", "first": "07-02", "second": "01-01"}),
                         (False, "07-02 is 182 days after 01-01"))
        self.assertTrue(record.evaluate_check({"id": "D", "kind": "before", "first": "07-03", "second": "01-01"})[1]
                        .endswith("in the same year; if 01-01 is in the following year, ask the user for both years"))


class ReplyLineLengthTests(unittest.TestCase):
    """_stated: a reply line is read up to STATED_MAX_LINE characters."""

    def test_the_longest_line_read(self):
        check = {"id": "B", "kind": "within_budget", "amounts": [700], "total_cap": 600}
        said = {"version": 1, "objective": {"text": "Plan", "quote": "Budget 600, catering 700."}, "items": [], "checks": [check]}
        line = "Catering at $700 is $100 over the $600 budget."
        at_limit = line + " " * (record.STATED_MAX_LINE - len(line) - 1) + "."
        self.assertEqual(len(at_limit), record.STATED_MAX_LINE)
        self.assertEqual(record.stated_checks(said, at_limit), {"B"})
        self.assertEqual(record.stated_checks(said, at_limit + "."), set())


class HookStateTests(unittest.TestCase):
    """show, pre-write and the Stop gate: a scope, an unusable state directory, five faults and the ledger's session."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rumbo branches ")
        self.addCleanup(self.temp.cleanup)
        os.makedirs(os.path.join(self.temp.name, ".rumbo"))
        self.path = os.path.join(self.temp.name, ".rumbo", "record.json")

    def write(self, document):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)

    def run_cli(self, *args, payload="", state=None):
        env = dict(os.environ, RUMBO_STATE_DIR=state or os.path.join(self.temp.name, "state"))
        return subprocess.run([sys.executable, str(SCRIPT), *args, "--record", self.path], input=payload,
                              capture_output=True, text=True, env=env, timeout=20)

    def test_show_names_an_item_s_scope(self):
        self.write({"version": 1, "objective": {"text": "Plan", "quote": "Plan."},
                    "items": [{"id": "I1", "text": "Maker-space team only", "quote": "Just the maker-space team.",
                               "status": "commitment", "scope": "this workshop only"}], "checks": []})
        self.assertIn("[commitment] I1 Maker-space team only (scope: this workshop only)", self.run_cli("show").stdout)

    def test_a_write_is_not_held_where_the_hold_cannot_be_remembered(self):
        self.write({"version": 1, "objective": {"text": "Plan", "quote": "Budget 600, catering 700."}, "items": [],
                    "checks": [{"id": "B", "kind": "within_budget", "amounts": [700], "total_cap": 600}]})
        payload = json.dumps({"session_id": "s1", "tool_name": "Write",
                              "tool_input": {"file_path": os.path.join(self.temp.name, "plan.md")}})
        not_a_directory = os.path.join(self.temp.name, "state-file")
        with open(not_a_directory, "w", encoding="utf-8") as handle:
            handle.write("x")
        for _ in range(2):
            output = json.loads(self.run_cli("pre-write", payload=payload, state=not_a_directory).stdout)["hookSpecificOutput"]
            self.assertNotIn("permissionDecision", output)
            self.assertIn("CONFLICT B", output["additionalContext"])

    def test_a_write_is_not_held_when_its_lines_cannot_be_marked_shown(self):
        # A hold needs the shown lines saved: without them every later write would
        # find the same lines new. Only the pre-write marker fails here, not the hold's.
        self.write({"version": 1, "objective": {"text": "Plan", "quote": "Budget 600, catering 700."}, "items": [],
                    "checks": [{"id": "B", "kind": "within_budget", "amounts": [700], "total_cap": 600}]})
        state = os.path.join(self.temp.name, "state")
        before = os.environ.get("RUMBO_STATE_DIR")
        os.environ["RUMBO_STATE_DIR"] = state
        try:
            os.makedirs(record._marker_path("s1", ".prewrite"))
        finally:
            if before is None:
                del os.environ["RUMBO_STATE_DIR"]
            else:
                os.environ["RUMBO_STATE_DIR"] = before
        payload = json.dumps({"session_id": "s1", "tool_name": "Write",
                              "tool_input": {"file_path": os.path.join(self.temp.name, "plan.md")}})
        output = json.loads(self.run_cli("pre-write", payload=payload, state=state).stdout)["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", output)
        self.assertIn("CONFLICT B", output["additionalContext"])

    def test_a_broken_record_block_names_five_faults(self):
        self.write({"version": 1, "objective": {"text": "Plan", "quote": "Plan."},
                    "items": [{"id": "I%d" % n} for n in range(1, 4)], "checks": []})
        reason = json.loads(self.run_cli("stop-gate", payload=json.dumps({"session_id": "s1"})).stdout)["reason"]
        self.assertEqual(sum(line.startswith("items[") for line in reason.splitlines()), 5)

    def test_the_ledger_keeps_the_session_that_verified_a_quote(self):
        self.write({"version": 1, "objective": {"text": "Plan", "quote": "Plan the day."}, "items": [], "checks": []})
        transcript = os.path.join(self.temp.name, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "message": {"content": "Plan the day."}}) + "\n")
        self.run_cli("stop-gate", payload=json.dumps({"session_id": "s1", "transcript_path": transcript}))
        with open(os.path.join(self.temp.name, ".rumbo", "verified-quotes.json"), encoding="utf-8") as handle:
            sessions = {row["session"] for row in json.load(handle)["quotes"].values()}
        self.assertEqual(sessions, {"s1"})


if __name__ == "__main__":
    unittest.main()
