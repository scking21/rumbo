"""The Shapley split of a failing budget or schedule in `explain`."""
from fractions import Fraction
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
SPEC = importlib.util.spec_from_file_location("plan_record", SCRIPT)
record = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(record)


def brute_shapley(values, cap):
    """Average added overrun over every order of adding the lines."""
    values = [Fraction(str(value)) for value in values]
    cap = Fraction(str(cap))
    shares = [Fraction(0)] * len(values)
    orders = list(itertools.permutations(range(len(values))))
    for order in orders:
        running = Fraction(0)
        for index in order:
            before = max(Fraction(0), running - cap)
            running += values[index]
            shares[index] += max(Fraction(0), running - cap) - before
    return [share / len(orders) for share in shares]


def explain(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "record.json"
        path.write_text(json.dumps(doc))
        result = subprocess.run([sys.executable, str(SCRIPT), "explain", "--record", str(path)],
                                capture_output=True, text=True, timeout=10)
        return result.returncode, json.loads(result.stdout)["checks"]


class OverrunSplitTests(unittest.TestCase):
    def test_matches_the_definition_over_every_order(self):
        cases = [([300, 200, 100], 450), ([75, 20, 75], 165), ([10, 10, 10, 10], 25),
                 (["19.99", "5", "0"], "20"), ([7, 3, 2, 9, 4], 11), (["0.1", "0.2", "0.3"], "0.25")]
        for values, cap in cases:
            with self.subTest(values=values, cap=cap):
                split = record._overrun_split(values, cap)
                expected = brute_shapley(values, cap)
                places = max(len(str(value).partition(".")[2]) for value in values + [cap])
                for shown, exact in zip(split["shares"], expected):
                    # Largest remainder rounding moves a share by less than one unit of its last place.
                    self.assertLess(abs(Fraction(shown) - exact), Fraction(1, 10 ** (places + 2)))
                total = sum(Fraction(str(value)) for value in values) - Fraction(str(cap))
                self.assertEqual(sum(Fraction(shown) for shown in split["shares"]), total)
                self.assertEqual(Fraction(split["over_by"]), total)

    def test_equal_lines_get_equal_exact_shares_and_a_zero_line_gets_nothing(self):
        split = record._overrun_split(["19.99", "5", "0"], "20")
        self.assertEqual(split["shares"], ["2.495", "2.495", "0"])
        self.assertFalse(split["rounded"])
        self.assertEqual(split["lines_that_clear_it_alone"], [0, 1])

    def test_lines_that_clear_it_alone_are_exactly_the_swing_lines(self):
        split = record._overrun_split([300, 200, 100], 450)
        self.assertEqual(split["lines_that_clear_it_alone"], [0, 1])
        self.assertEqual(split["over_by"], "150")
        self.assertTrue(split["rounded"])
        self.assertEqual(split["shares"], ["58.34", "58.33", "33.33"])
        self.assertEqual(record._overrun_split([100, 100, 100], 150)["lines_that_clear_it_alone"], [])

    def test_no_split_when_within_the_limit(self):
        self.assertIsNone(record._overrun_split([100, 50], 150))

    def test_large_or_odd_inputs_say_why_they_are_not_split(self):
        self.assertEqual(record._overrun_split(list(range(1, 18)), 10)["not_computed"], "more than 16 lines")
        self.assertEqual(record._overrun_split([5], -1)["not_computed"], "the limit is below zero")
        many = record._overrun_split(["1e-50", "1"], "0.5")
        self.assertEqual(many["not_computed"], "more than 40 decimal places")
        self.assertIsNone(many["shares"])
        self.assertEqual(many["lines_that_clear_it_alone"], [1])

    def test_sixteen_lines_stay_fast(self):
        import time
        start = time.monotonic()
        split = record._overrun_split(["%d.%02d" % (i * 13 + 7, i * 7 % 100) for i in range(16)], 100)
        self.assertLess(time.monotonic() - start, 2)
        self.assertEqual(len(split["shares"]), 16)

    def test_explain_reports_the_split_for_a_failing_budget(self):
        doc = dict(version=1, objective=dict(text="Offsite", quote="Venue $300, catering $45 per guest for 6 guests, AV $100, budget $600."),
                   items=[], checks=[dict(id="C1", kind="within_budget", amounts=[300, {"unit": 45, "quantity": 6}, 100],
                                          total_cap=600)])
        code, rows = explain(doc)
        self.assertEqual(code, 1)
        split = rows[0]["overrun_split"]
        self.assertEqual(split["over_by"], "70")
        self.assertEqual(split["lines_that_clear_it_alone"], [0, 1, 2])
        self.assertEqual(sum(Fraction(share) for share in split["shares"]), 70)

    def test_explain_reports_the_split_for_a_schedule_that_runs_over(self):
        doc = dict(version=1, objective=dict(text="Sessions", quote="Start 09:45, sessions of 75, 20 and 75 minutes, done by 12:30."),
                   items=[], checks=[dict(id="C1", kind="fits_window", start="09:45", segments_min=[75, 20, 75], end="12:30")])
        _, rows = explain(doc)
        split = rows[0]["overrun_split"]
        self.assertEqual(split["over_by"], "5")
        self.assertEqual(split["shares"], ["1.67", "1.67", "1.66"])

    def test_overnight_window_uses_the_next_day_end(self):
        doc = dict(version=1, objective=dict(text="Night", quote="From 21:00 to 01:00, sets of 120 and 150 minutes."),
                   items=[], checks=[dict(id="C1", kind="fits_window", start="21:00", segments_min=[120, 150],
                                          end="01:00", end_next_day=True)])
        _, rows = explain(doc)
        self.assertEqual(rows[0]["overrun_split"]["over_by"], "30")
        self.assertEqual(rows[0]["overrun_split"]["lines_that_clear_it_alone"], [0, 1])

    def test_passing_checks_have_no_split(self):
        doc = dict(version=1, objective=dict(text="Fits", quote="Venue $300, budget $600; 09:00 to 10:00 with 60 minutes."),
                   items=[], checks=[dict(id="C1", kind="within_budget", amounts=[300], total_cap=600),
                                     dict(id="C2", kind="fits_window", start="09:00", segments_min=[60], end="10:00")])
        _, rows = explain(doc)
        self.assertNotIn("overrun_split", rows[0])
        self.assertNotIn("overrun_split", rows[1])


if __name__ == "__main__":
    unittest.main()
