"""A date keeps its explicit year and a range accepts only whole minutes."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import record  # noqa: E402


def plan(quote, check):
    return dict(version=1, objective=dict(text="Review deadline", quote=quote), items=[],
                checks=[dict(check, id="date")], target="Plan",
                outcomes=[dict(id="review", text="Plan", acceptance="Meets deadline", owner="editor",
                               status="verified", evidence="Reviewed", required_checks=["date"])])


class CalendarSourcesTests(unittest.TestCase):
    def test_crossing_years_cannot_reverse_a_missed_deadline(self):
        dates = dict(kind="before", first="2026-03-20", second="2027-03-21")
        for quote in (
            "Review on 2027-03-20. Deadline 2026-03-21.",
            "Review 2027/3/20. Deadline 2026/03/21.",
            "Review on 2027.3.20. Deadline 2026.3.21.",
            "3/20/2027 and 21/3/2026",
            "20.03.2027 and 03.21.2026",
            "March 20, 2027 and 21 March 2026",
            "March twentieth, 2027 and the twenty-first of March 2026",
            "20-Mar-2027 and 21-Mar-2026",
        ):
            with self.subTest(quote=quote):
                doc = plan(quote, dates)
                row, = record.explain_checks(doc)
                self.assertEqual((row["status"], row["day_margin"]), ("UNSOURCED", 366))
                self.assertEqual(row["unsourced"], ["first date 2026-03-20", "second date 2027-03-21"])
                correct = plan(quote, dict(dates, first="2027-03-20", second="2026-03-21"))
                actual, = record.explain_checks(correct)
                self.assertEqual((actual["status"], actual["day_margin"], actual["unsourced"]),
                                 ("FAIL", -364, []))
        with tempfile.TemporaryDirectory() as tmp:
            report = record.outcome_report(doc, tmp)
            self.assertEqual(report["status"], "CONTINUE")
            self.assertEqual(report["outcomes"][0]["required_checks"][0]["state"], "unsourced")

    def test_punctuation_and_the_far_end_of_a_range_do_not_separate_a_year(self):
        for label in ("Review:", "Review-", "Review #", "Review, ", "Review — ", ""):
            text = label + "2027-03-20. Deadline:2026-03-21."
            self.assertEqual(record._is_date_sourced("2026-03-20", text), (True, False), text)
            self.assertEqual(record._is_date_sourced("2027-03-21", text), (True, False), text)
            self.assertEqual(record._is_date_sourced("2027-03-20", text), (True, True), text)
        for quote in ("March 20–23, 2027. March 21–25, 2026.",
                      "20–23 March 2027. 21–25 March 2026.",
                      "March 20 through 23, 2027. March 21 to 25, 2026."):
            with self.subTest(quote=quote):
                for day in ("20", "23"):
                    self.assertEqual(record._is_date_sourced("2026-03-" + day, quote), (True, False))
                    self.assertEqual(record._is_date_sourced("2027-03-" + day, quote), (True, True))
        # An adjacent quote or another full date cannot donate an explicit year.
        self.assertEqual(record._is_date_sourced("2026-03-20", "In 2026, March 20\n2027"), (True, True))
        self.assertEqual(record._is_date_sourced("2026-03-20", "2026 March 20, 2027-03-21"), (True, True))

    def test_standalone_years_unambiguous_dates_and_dates_without_years(self):
        for quote in ("In 2026, review March 20 and send March 21.",
                      "2026-03-20T08:30 and 2026-03-21T18:30",
                      "2027-03-20, 2026-03-20, 2026-03-21 and March 21, 2028",
                      "Compare 2027-03-20 and 2026-03-21 with March 20th, 2026."):
            with self.subTest(quote=quote):
                for day in ("03-20", "03-21"):
                    self.assertEqual(record._is_date_sourced(day, quote), (True, False))
                    self.assertEqual(record._is_date_sourced("2026-" + day, quote), (True, True))
        self.assertEqual(record._is_date_sourced("0001-03-20", "On 0001-03-20"), (True, True))
        self.assertFalse(record._is_date_sourced("0001-03-20", "March 20, page 1")[1])

    def test_range_with_exact_seconds_keeps_its_duration(self):
        window = dict(kind="fits_window", start="23:35", end="00:15", end_next_day=True, segments_min=[40])
        for quote in ("23:35:00 to 00:15:00", "23:35–00:15:00", "23:35:00 until 00:15",
                      "Start the show at 23:35:00 and end it at 00:15:00.",
                      "11:35:00 pm to 12:15:00 am"):
            with self.subTest(quote=quote):
                row, = record.explain_checks(plan(quote, window))
                self.assertEqual(row["status"], "PASS", row)
                self.assertEqual(record._range_spans(quote), {40})

    def test_fractional_seconds_do_not_prove_whole_minute_endpoints(self):
        for text in ("Start at 23:35:00.5", "Start at 23:35:00,250", "Start at 23:35:55"):
            self.assertFalse(record._is_time_sourced("23:35", text), text)
        self.assertTrue(record._is_time_sourced("23:35", "Start at 23:35:00."))

    def test_explicit_seconds_use_the_same_clock_as_the_individual_endpoints(self):
        for quote in ("11:00:00 to 1:00:00 am", "11:00:00–1:00:00",
                      "Start at 11:00:00 and finish at 1:00:00 am."):
            self.assertEqual(record._range_spans(quote), {840}, quote)
            self.assertFalse(record._is_time_sourced("23:00", quote))
        self.assertEqual(record._range_spans("11:00 to 1:00 am"), {120})

    def test_attached_alphabetic_clock_labels_keep_whole_minute_clocks(self):
        for quote in ("Start:10:12:00 to 10:15:00",
                      "Start:10:12:00 to End:10:15:00",
                      "Window:10:12:00–End:10:15:00"):
            with self.subTest(quote=quote):
                self.assertEqual(record._sourced_times(quote), {(10, 12), (10, 15)})
                self.assertEqual(record._range_spans(quote), {3})

    def test_attached_labels_do_not_relax_seconds_or_numeric_prefix_guards(self):
        for quote in ("Start:10:12:01 to End:10:15:00",
                      "Start:10:12:00.9 to End:10:15:00",
                      "11:11:10:00 to 11:15:00",
                      "9:10:12:00 to 10:15:00",
                      "9Start:10:12:00 to 10:15:00",
                      "9:Start:10:12:00 to 10:15:00"):
            with self.subTest(quote=quote):
                self.assertEqual(record._range_spans(quote), set())
                self.assertNotIn((10, 12), record._sourced_times(quote))

    def test_attached_until_preserves_the_range_connector(self):
        self.assertEqual(record._range_spans("From:10:12:00 until:10:15:00"), {3})
        self.assertEqual(record._range_spans("From:23:35 UNTIL:00:15"), {40})
        self.assertFalse(record._range_spans("From:10:12:00 until:10:15:00.9"))
        self.assertFalse(record._range_spans("From:10:12:00 End:10:15:00"))

    def test_only_attached_time_labels_introduce_clocks(self):
        self.assertEqual(record._range_spans("START:10:12 to Finish:10:15"), {3})
        for label in ("Ratio", "ID", "Count", "Restart"):
            quote = label + ":10:12 to End:10:15"
            self.assertNotIn((10, 12), record._sourced_times(quote))
            self.assertFalse(record._range_spans(quote))
        self.assertNotIn((10, 12), record._sourced_times("Start:10:12.09"))

    def test_fractional_tail_cannot_become_a_new_clock(self):
        for separator in (",", "."):
            for suffix in ("9", "09", "9am", "09:00"):
                quote = "10:12:00" + separator + suffix + " to 10:15:00"
                self.assertEqual(record._range_spans(quote), set(), quote)
                self.assertFalse(record._is_time_sourced("09:00", quote), quote)
        self.assertEqual(record._range_spans("10:12:00, 9 to 10:15:00"), {75})

    def test_prefixed_fraction_is_not_a_second_time_in_another_notation(self):
        for tail in ("9", "9am", "09:00", "9h30", "0900h", "9.15pm", "9 o’clock"):
            for prefix in ("Start:", "Start: ", "(", "9:", ""):
                quote = prefix + "10:12:00," + tail + " to 10:15:00"
                with self.subTest(quote=quote):
                    self.assertEqual(record._sourced_times(quote), {(10, 15)})
                    self.assertEqual(record._range_spans(quote), set())
        self.assertTrue(record._is_time_sourced("09:00", "9:00: welcome"))
        self.assertTrue(record._is_time_sourced("09:00", "10:12:00, 9am"))

    def test_nonzero_or_partial_seconds_and_disconnected_times_give_no_span(self):
        for quote in ("23:35:20 to 00:15:00", "23:35:00 to 00:15:01", "23:35:00 to 00:15:00.9",
                      "23:35:00.2 to 00:15:00", "23:35:00 to 00:15:000", "23:35:00 to 00:15:00:00",
                      "Start at 23:35:00 and end at 00:15:15.", "23:35:00 start. Doors 00:15:00."):
            with self.subTest(quote=quote):
                self.assertEqual(record._range_spans(quote), set())
