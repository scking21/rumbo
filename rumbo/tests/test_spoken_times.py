"""Times, dates and amounts as people write them source the values they name (0.3.48).

The phrasing probe asked the gate about 152 ways users say an amount, a time, a
span or a date. 0.3.47 called the user's own value an assumption in 23 of them:
"midday", "from noon to 1pm", "nine am", "5 o'clock", "September eighteenth",
"9h00", "1700 hours", "$2.5MM", "$3 mil", "50 cents". An agent
that obeys the gate then asks the user to confirm a value they gave. These
tests keep the words read as the values they name, and keep the words that
name nothing ("nine people", "you may first want to") from sourcing a value.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import record  # noqa: E402


def window(**fields):
    check = {"id": "C1", "kind": "fits_window", "label": "day", "start": "09:00", "end": "17:00",
             "segments_min": [60]}
    check.update(fields)
    return check


def times(text):
    return record._sourced_times(text)


class MiddayTests(unittest.TestCase):
    def test_midday_is_noon(self):
        for text in ("We break at midday.", "lunch at mid-day", "Midday sharp", "noon"):
            self.assertIn((12, 0), times(text), text)

    def test_the_value_words_include_midday(self):
        self.assertTrue(record.NAMES_VALUE["fits_window"].search("we stop at midday"))


class ClockWordRangeTests(unittest.TestCase):
    def test_noon_and_midnight_end_ranges(self):
        cases = {"lunch from noon to 1pm": 60, "12 noon-1pm": 60, "10pm to midnight": 120,
                 "9:00 - noon": 180, "noon-1:30": 90, "11:30-noon": 30, "midday to 2pm": 120}
        for text, minutes in cases.items():
            self.assertIn(minutes, record._range_spans(text), text)

    def test_noon_alone_spans_nothing(self):
        for text in ("after noon we eat", "noon", "see you at midnight"):
            self.assertEqual(record._range_spans(text), set(), text)

    def test_a_bare_hour_before_noon_or_midnight_starts_a_range(self):
        self.assertIn((9, 0), times("from 9 until noon"))
        self.assertNotIn((21, 0), times("from 9 until noon"))
        self.assertIn((21, 0), times("9 to midnight"))
        self.assertNotIn((9, 0), times("9 to midnight"))

    def test_a_source_range_to_noon_sources_its_minutes(self):
        self.assertTrue(record._is_minutes_sourced(60, "Lunch runs from noon to 1pm."))


class SpokenHourTests(unittest.TestCase):
    def test_hours_in_words_with_their_half(self):
        cases = {"doors at nine am": (9, 0), "nine a.m. start": (9, 0), "Twelve PM lunch": (12, 0),
                 "twelve am": (0, 0), "ends at five pm": (17, 0), "9 o'clock in the morning": (9, 0),
                 "five o'clock in the afternoon": (17, 0), "9 o'clock tonight": (21, 0),
                 "eight o’clock at night": (20, 0), "seven oclock pm": (19, 0)}
        for text, value in cases.items():
            self.assertIn(value, times(text), text)

    def test_oclock_without_a_half_is_either_half(self):
        self.assertTrue({(5, 0), (17, 0)} <= times("we wrap at five o'clock"))
        self.assertTrue({(12, 0), (0, 0)} <= times("twelve o'clock"))

    def test_a_said_half_is_the_only_half(self):
        self.assertNotIn((9, 0), times("9 o'clock tonight"))
        self.assertNotIn((17, 0), times("five o'clock in the morning"))

    def test_counts_and_other_words_are_not_times(self):
        for text in ("nine people", "the nine amendments", "at nine", "I am three days out", "$9 o'clock",
                     "19 o'clock", "one a month", "ten minutes"):
            found = times(text)
            self.assertFalse(found & {(9, 0), (21, 0), (3, 0), (15, 0), (1, 0), (13, 0), (10, 0), (22, 0)},
                             (text, found))

    def test_an_hour_with_its_half_of_the_day(self):
        cases = {"9 in the morning": (9, 0), "9 at night": (21, 0), "8 in the evening": (20, 0),
                 "3 in the afternoon": (15, 0), "nine in the morning": (9, 0)}
        for text, value in cases.items():
            self.assertIn(value, times(text), text)
        for text, value in (("9 at night", (9, 0)), ("100 in the morning", (10, 0)), ("$9 in the morning", (9, 0)),
                            ("15 in the afternoon", (15, 0)), ("9:30 in the morning", (9, 0))):
            self.assertNotIn(value, times(text), text)
        # Twelve's half is not plain from the words: either.
        self.assertTrue({(0, 0), (12, 0)} <= times("twelve at night"))

    def test_half_past_and_quarter_to(self):
        cases = {"half past nine": {(9, 30), (21, 30)}, "a quarter past 9": {(9, 15), (21, 15)},
                 "quarter to ten": {(9, 45), (21, 45)}, "quarter to 12": {(11, 45), (23, 45)},
                 "quarter to twelve am": {(11, 45)}, "half past two in the afternoon": {(14, 30)}}
        for text, values in cases.items():
            self.assertTrue(values <= times(text), (text, times(text)))
        self.assertNotIn((21, 30), times("half past nine in the morning"))
        self.assertNotIn((21, 45), times("quarter to ten in the morning"))
        self.assertFalse(times("half to nine"))

    def test_the_hour_of_a_fraction_is_not_a_whole_hour_too(self):
        # "half past nine am" said 9:30, not 9:00; "quarter to ten am" said 9:45, not 10:00.
        cases = {"half past nine am": {(9, 30)}, "quarter to ten am": {(9, 45)},
                 "quarter past nine in the morning": {(9, 15)}, "at half past 9 pm": {(21, 30)},
                 "half past nine am and 9am": {(9, 0), (9, 30)},
                 "at 9pm, then quarter past 9 pm": {(21, 0), (21, 15)}}
        for text, values in cases.items():
            self.assertEqual(times(text), values, text)

    def test_a_fraction_of_noon_or_midnight_is_not_noon_or_midnight(self):
        # "quarter to midnight" said 23:45; before 0.3.52 it sourced 00:00 and not 23:45, so the
        # user's own time read as the agent's and a time 15 minutes off read as theirs.
        cases = {"the hall closes at quarter to midnight": {(23, 45)}, "quarter past midnight": {(0, 15)},
                 "half past midnight": {(0, 30)}, "quarter to noon": {(11, 45)}, "half past noon": {(12, 30)},
                 "quarter after midday": {(12, 15)}, "quarter to twelve noon": {(11, 45)},
                 "quarter to 12 midnight": {(23, 45)}, "half past twelve noon": {(12, 30)},
                 "lunch at quarter past noon, back by 1pm": {(12, 15), (13, 0)},
                 "doors at quarter to midnight, close at midnight": {(23, 45), (0, 0)}}
        for text, values in cases.items():
            self.assertEqual(times(text), values, text)
        self.assertFalse(times("half to midnight"))
        self.assertEqual(times("from 9 until noon"), {(9, 0), (12, 0)})

    def test_a_digit_hour_against_its_meridiem(self):
        # "half past 9am" said 9:30; before 0.3.52 it sourced 9:00, as "9am" alone does.
        cases = {"half past 9am": {(9, 30)}, "quarter to 10pm": {(21, 45)}, "quarter past 3p.m.": {(15, 15)},
                 "quarter after 11AM": {(11, 15)}}
        for text, values in cases.items():
            self.assertEqual(times(text), values, text)
        self.assertFalse(times("half past 9amazing"))

    def test_quarter_to_twelve_with_am_or_pm_is_either_reading(self):
        # The am can be the time's (11:45am) or twelve's (12am is midnight, so 23:45); people
        # say both, so either is the user's value (0.3.52). Other hours, and "in the morning"
        # or "at night", have one reading.
        for text in ("quarter to twelve am", "quarter to twelve pm", "quarter to 12 a.m.", "quarter to 12pm"):
            self.assertEqual(times(text), {(11, 45), (23, 45)}, text)
        self.assertEqual(times("quarter to twelve in the morning"), {(11, 45)})
        self.assertEqual(times("quarter to twelve at night"), {(23, 45)})
        self.assertEqual(times("half past twelve am"), {(0, 30)})
        self.assertEqual(times("quarter to one pm"), {(12, 45)})

    def test_the_minutes_of_a_spoken_time_are_not_an_hour(self):
        # "eleven ten am" said 11:10, not 10:00 as well.
        self.assertEqual(times("Doors open at eleven ten am and close at noon."), {(11, 10), (12, 0)})
        self.assertEqual(times("ten oh five in the morning"), {(10, 5)})
        self.assertEqual(times("eleven ten am, then ten am"), {(10, 0), (11, 10)})

    def test_a_window_start_inside_a_fraction_stays_unsourced(self):
        doc = {"version": 1, "objective": {"text": "Plan", "quote": "Plan the talk."},
               "items": [{"id": "I1", "text": "doors", "status": "commitment",
                          "quote": "Doors open at half past nine am and close at ten am. The talk lasts one hour."}],
               "checks": [window(refs=["I1"], start="09:00", end="10:00")]}
        labels = [label for label, _reading, _value in record._unsourced(doc, doc["checks"][0])]
        self.assertIn("start 09:00", labels)
        self.assertNotIn("end 10:00", labels)

    def test_minutes_in_words_with_their_half(self):
        cases = {"nine thirty am": (9, 30), "nine-thirty a.m.": (9, 30), "nine fifteen pm": (21, 15),
                 "ten oh five in the morning": (10, 5), "seven forty-five in the evening": (19, 45)}
        for text, value in cases.items():
            self.assertIn(value, times(text), text)
        # Without am, pm or the half of the day, "nine thirty" may be a count.
        for text in ("nine thirty", "nine thirty people"):
            self.assertFalse(times(text), text)

    def test_a_check_start_said_in_words_is_sourced(self):
        doc = {"version": 1, "objective": {"text": "Plan", "quote": "Plan the day."},
               "items": [{"id": "I1", "text": "doors", "quote": "Doors open at nine am, wrap by five pm.",
                         "status": "commitment"}],
               "checks": [window(refs=["I1"])]}
        labels = [label for label, _reading, _value in record._unsourced(doc, doc["checks"][0])]
        self.assertNotIn("start 09:00", labels)
        self.assertNotIn("end 17:00", labels)

    def test_a_reply_line_that_says_the_hour_in_words_names_it(self):
        self.assertTrue(record._says("time", "09:00", "I assumed doors at nine am?"))
        self.assertFalse(record._says("time", "09:00", "I assumed doors at ten am?"))
        self.assertTrue(record._says("time", "09:30", "Doors at half past nine am?"))
        self.assertTrue(record._says("time", "09:45", "Start at quarter to ten am?"))

    def test_a_value_that_is_no_time_or_date_is_said_by_no_line(self):
        # int() cannot read "²". Validation refuses such a record, but the reader is
        # also called on its own, and 0.3.47 raised here.
        for line in ("Starts noon", "half past", "Starts 12:00"):
            self.assertFalse(record._says("time", "²:00", line), line)
        self.assertFalse(record._says("date", "2027-02-30", "February thirtieth"))
        self.assertFalse(record._says("date", "09-45", "September 45"))


class OrdinalDateTests(unittest.TestCase):
    def sourced(self, date, text):
        return record._is_date_sourced(date, text)[0]

    def test_days_in_words_source_their_date(self):
        cases = [("2027-09-18", "September eighteenth"), ("2027-09-18", "the eighteenth of September"),
                 ("2027-09-18", "Sept. eighteenth"), ("2027-09-18", "September the eighteenth"),
                 ("2027-05-01", "May first"), ("2027-05-01", "the first of May"),
                 ("2027-06-21", "June twenty-first"), ("2027-06-21", "June twenty first"),
                 ("2027-03-31", "March thirty-first"), ("2027-03-30", "the thirtieth of March"),
                 ("2027-03-20", "march twentieth"), ("2027-08-02", "second of August"),
                 ("2027-10-04", "fourth of october"), ("2027-03-01", "Mar. first")]
        for date, text in cases:
            self.assertTrue(self.sourced(date, text), (date, text))

    def test_a_compound_day_is_not_its_last_word(self):
        # "the twenty-first of June" is June 21, not June 1 as well.
        for text in ("delivery is the twenty-first of June", "the twenty first of June", "the thirty-first of May"):
            self.assertFalse(record._is_date_sourced("2027-06-01", text)[0], text)
            self.assertFalse(record._is_date_sourced("2027-05-01", text)[0], text)
        self.assertTrue(record._is_date_sourced("2027-06-21", "the twenty-first of June")[0])
        self.assertTrue(record._is_date_sourced("2027-06-01", "on the first of June")[0])

    def test_other_days_and_other_words_do_not(self):
        cases = [("2027-09-17", "September eighteenth"), ("2027-05-01", "you may first want to check"),
                 ("2027-06-01", "June twenty-first"), ("2027-03-13", "March third"),
                 ("2027-03-01", "this could mar the first draft"), ("2027-05-01", "the first of may")]
        for date, text in cases:
            self.assertFalse(self.sourced(date, text), (date, text))

    def test_spreadsheet_and_dotted_dates(self):
        for text in ("18.09.2027", "18.9.2027", "on 18.09.27", "9.18.2027", "18-Sep", "18-Sep-2027",
                     "2027-9-18", "2027.09.18", "2027.9.18"):
            self.assertTrue(self.sourced("2027-09-18", text), text)
        # "Sep-18" is September 2018 in a spreadsheet; "18.9" is a decimal; a version
        # string is no date.
        for text in ("Sep-18", "18.9.", "18.9", "costs 18.9 and 2027", "v18.09.20", "118.09.2027",
                     "18.09.2027.5", "2027-9-180", "2027-9-18Tue", "18.09.2027x", "17-Sep"):
            self.assertFalse(self.sourced("2027-09-18", text), text)

    def test_a_reply_line_that_says_the_day_in_words_names_it(self):
        self.assertTrue(record._says("date", "2027-09-18", "Is the deadline September eighteenth?"))
        self.assertTrue(record._says("date", "2027-06-21", "June twenty-first?"))
        self.assertFalse(record._says("date", "2027-06-21", "June twenty-second?"))


class WrittenTimeTests(unittest.TestCase):
    def test_h_and_military_times(self):
        cases = {"9h00": (9, 0), "doors 17h30": (17, 30), "1700 hours": (17, 0), "0900h": (9, 0),
                 "0130 hrs": (1, 30)}
        for text, value in cases.items():
            self.assertIn(value, times(text), text)

    def test_other_digits_with_h_are_not_times(self):
        for text in ("8h", "$12h30", "2400 hours", "x9h00", "0900", "24h00"):
            self.assertFalse(times(text), text)


class MoneyScaleTests(unittest.TestCase):
    def money(self, text):
        return sorted(float(value) for value in record._sourced_numbers(text, record.MONEY_EXCLUDED_UNIT))

    def test_finance_scales_are_millions(self):
        for text in ("$2.5MM", "$2.5 mil", "2.5m dollars", "\u20ac2.5mn budget", "the $2.5m deal"):
            self.assertEqual(self.money(text), [2500000.0], text)

    def test_a_scale_letter_without_money_stays_a_number(self):
        for text, values in (("5m of cable", [5.0]), ("5 mil plastic", [5.0]), ("2.5M users", [2.5]),
                             ("5mm screws for $3", [3.0, 5.0]), ("$4 military", [4.0])):
            self.assertEqual(self.money(text), values, text)

    def test_a_point_after_the_sign_is_a_fraction_of_one(self):
        self.assertEqual(self.money("$.50 each"), [0.5])
        self.assertEqual(self.money("It is $.50."), [0.5])
        for text in ("-$.50", "$.5M", "$.50.5", "x$.5"):
            self.assertNotIn(0.5, self.money(text), text)

    def test_cents_are_hundredths_of_a_dollar(self):
        self.assertEqual(self.money("50 cents each"), [0.5])
        self.assertEqual(self.money("fifty cents each"), [0.5])
        self.assertEqual(self.money("50 cents each plus $50"), [0.5, 50.0])
        self.assertEqual(self.money("$5 cents"), [5.0])
        self.assertTrue(record._is_money_sourced(0.5, "Coffee is 50 cents a cup."))


if __name__ == "__main__":
    unittest.main()
