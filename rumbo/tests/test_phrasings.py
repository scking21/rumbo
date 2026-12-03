"""How users write values: the phrasings the source check reads, and the few it leaves (0.3.48).

A probe of 152 ways people write an amount, a count, a duration, a time or a date.
0.3.47 called the user's own value an assumption in 23 of them. Each phrasing here
must source its value, except the ones in LEFT: those are ambiguous, or are
excluded on purpose by SPEC.md, and the check leaves them to the agent to ask
about. A change that reads more or fewer of them shows here.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import record  # noqa: E402

READERS = {
    "money": lambda value, text: record._is_money_sourced(value, text),
    "number": lambda value, text: record._is_number_sourced(value, text),
    "minutes": lambda value, text: record._is_minutes_sourced(value, text),
    "time": lambda value, text: record._is_time_sourced(value, text),
    "date": lambda value, text: record._is_date_sourced(value, text)[0],
}

CASES = [
 # money
 ("money", 1200, ["The venue is $1,200.", "The venue is $1200.", "The venue costs 1,200 dollars.", "Venue: USD 1,200",
                "The venue is $1.2k.", "The venue is 1.2k dollars.", "twelve hundred dollars for the venue",
                "The venue is $1,200.00.", "Venue €1,200", "Venue £1,200", "venue at 1200 bucks", "$1,200/day for the venue",
                "The venue quote is $1,200 per day.", "one thousand two hundred dollars", "a $1,200 venue",
                "budget of $1.2K", "1.2 thousand dollars", "$1 200", "1200 USD", "1,200 EUR", "$1,200-ish",
                "(about $1,200)", "venue=$1,200", "Venue — $1,200", "venue ($1,200)", "$1,200!", "US$1,200", "$ 1,200"]),
 ("money", 15, ["$15 per person", "15 dollars each", "fifteen dollars a head", "$15/person", "$15pp", "$15 a head",
              "15 bucks per person", "fifteen bucks", "$15.00 each", "15$ each", "15,- per person", "costs 15 per person"]),
 ("money", 2500000, ["$2.5M budget", "$2.5 million", "2.5 million dollars", "two and a half million dollars", "$2,500,000",
                   "$2.5MM", "2.5m dollars", "$2.5 mil"]),
 ("money", 0.5, ["50 cents each", "$0.50 each", "$.50 each", "half a dollar each"]),
 # number
 ("number", 150, ["150 attendees", "about 150 people", "a hundred and fifty people", "one hundred fifty guests", "150-person event",
                "~150 people", "150ish people", "150+ people", "headcount: 150", "1 5 0"]),
 # minutes
 ("minutes", 45, ["a 45-minute talk", "45 minutes", "45 min", "45 mins", "45-min talk", "three quarters of an hour",
                "forty-five minutes", "45m talk", "0.75 hours", "45 minute talk", "45min", "talks of 45 minutes each"]),
 ("minutes", 90, ["90 minutes", "an hour and a half", "1.5 hours", "1.5h", "one and a half hours", "1h30", "1 hour 30 minutes",
                "1hr 30min", "90-minute workshop", "ninety minutes", "1:30 long", "an hour-and-a-half session"]),
 ("minutes", 60, ["one hour", "an hour", "1 hour", "60 minutes", "1h", "a 1-hour panel", "lunch 12-1pm", "lunch 12:00-13:00",
                "lunch from noon to 1pm", "15:45 to 16:45", "60-minute", "1 hr", "an hour-long panel", "hour-long panel"]),
 # times
 ("time", "09:00", ["9am", "9 am", "9:00", "09:00", "9 a.m.", "9:00am", "9 o'clock in the morning", "nine am", "9AM", "at 9",
                   "doors 9-5", "9:00 sharp", "9h00", "0900", "9.00am", "from 9 until noon"]),
 ("time", "17:00", ["5pm", "5 pm", "17:00", "5:00 pm", "5 p.m.", "five pm", "9-5pm", "9 to 5pm", "1700 hours", "5pm sharp", "9am-5pm"]),
 ("time", "12:00", ["noon", "12pm", "12:00", "midday", "12 noon"]),
 # dates
 ("date", "2027-09-18", ["September 18", "Sept 18", "Sep 18", "18 September", "the 18th of September", "Sept. 18th", "9/18",
                       "2027-09-18", "September 18-19", "Sept 18–19, 2027", "18-19 September", "Saturday, September 18",
                       "September 18th", "Sep. 18", "18th Sept", "September eighteenth", "on the 18th of Sept", "18/9",
                       "Sept 17 to 18", "Sept 18 through 20"]),
]

# Left unsourced on purpose: no half of the day ("at 9", "doors 9-5"), a bare number
# ("0900", "1 5 0"), a clock reading of a length ("1:30 long"), digits split by a
# space ("$1 200"), and spelled fractions of an amount, which SPEC.md excludes
# ("two and a half million dollars", "half a dollar"). "hour-long" without its
# article is the one plain miss.
LEFT = {
    ("money", 1200, "$1 200"),
    ("money", 2500000, "two and a half million dollars"),
    ("money", 0.5, "half a dollar each"),
    ("number", 150, "1 5 0"),
    ("minutes", 90, "1:30 long"),
    ("minutes", 60, "hour-long panel"),
    ("time", "09:00", "at 9"),
    ("time", "09:00", "doors 9-5"),
    ("time", "09:00", "0900"),
}


class PhrasingTests(unittest.TestCase):
    def test_each_phrasing_sources_its_value_unless_left(self):
        for kind, value, phrasings in CASES:
            for text in phrasings:
                with self.subTest(kind=kind, value=value, text=text):
                    self.assertEqual(READERS[kind](value, text), (kind, value, text) not in LEFT)

    def test_the_probe_is_the_size_its_notes_give(self):
        self.assertEqual(sum(len(phrasings) for _kind, _value, phrasings in CASES), 152)
        self.assertEqual(len(LEFT), 9)


if __name__ == "__main__":
    unittest.main()
