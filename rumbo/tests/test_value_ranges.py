"""Ranges in within_budget amounts and fits_window segments, checked against every combination of values."""
import itertools
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import record  # noqa: E402
from test_finishes_by import Project, document  # noqa: E402

SAID = ("Budget is $30,000 at most. Counters run $6 to 7.5k, cabinets $14,000, labor $8,000 to $9,000, "
        "and 10 to 12 stools at $45 each.")
BUDGET = {"id": "C1", "kind": "within_budget", "total_cap": 30000,
          "amounts": [[6000, 7500], 14000, [8000, 9000], {"unit": 45, "quantity": [10, 12]}]}
DAY = "We have 9:00 to 12:00. The talk takes 1 to 2 hours, setup 45 minutes and questions 30 to 60 minutes."
WINDOW = {"id": "C1", "kind": "fits_window", "start": "09:00", "end": "12:00", "segments_min": [[60, 120], 45, [30, 60]]}


def ranged(rng, most):
    low = rng.randrange(1, most)
    return rng.choice((low, [low, low + rng.randrange(4)]))


def choices(value):
    low, high = record._ends(value)
    return range(low, high + 1)


class EveryCombination(unittest.TestCase):
    def verdicts(self, check, values, build):
        """The check's own verdict, and each combination's with single values."""
        passed, detail = record.evaluate_check(check)
        single = [(sum(combo), record.evaluate_check(build(combo))[0])
                  for combo in itertools.product(*map(choices, values))]
        self.assertEqual(passed, all(fits for _total, fits in single), check)
        if not passed and "even with every range" in detail:
            self.assertFalse(any(fits for _total, fits in single), check)
        elif not passed and "or less" in detail:
            room = int(detail.split("come to ")[1].split()[0])
            fixed = sum(value for value in values if not isinstance(value, list))
            for total, fits in single:
                self.assertEqual(fits, total - fixed <= room, (check, detail))

    def test_budgets(self):
        rng = random.Random(5)
        for seed in range(300):
            values = [ranged(rng, 9) for _ in range(rng.randrange(1, 5))]
            check = dict(BUDGET, amounts=values, total_cap=rng.randrange(1, 30))
            with self.subTest(seed=seed):
                self.verdicts(check, values, lambda combo: dict(check, amounts=list(combo)))

    def test_windows(self):
        rng = random.Random(6)
        for seed in range(300):
            values = [ranged(rng, 9) for _ in range(rng.randrange(1, 5))]
            check = dict(WINDOW, segments_min=values, end="09:%02d" % rng.randrange(1, 30))
            with self.subTest(seed=seed):
                self.verdicts(check, values, lambda combo: dict(check, segments_min=list(combo)))

    def test_prices_per_unit(self):
        rng = random.Random(7)
        for seed in range(200):
            unit, quantity = ranged(rng, 9), ranged(rng, 9)
            check = dict(BUDGET, amounts=[{"unit": unit, "quantity": quantity}], total_cap=rng.randrange(1, 90))
            every = [record.evaluate_check(dict(check, amounts=[{"unit": one, "quantity": count}]))[0]
                     for one in choices(unit) for count in choices(quantity)]
            self.assertEqual(record.evaluate_check(check)[0], all(every), check)


class RangeLines(Project):
    def lines(self, text, check, command=("check",), reply=""):
        self.write(document(check, text))
        return self.run_record(*command, "--record", self.path, payload=reply).stdout

    def test_a_budget_that_only_the_high_end_breaks(self):
        shown = self.lines(SAID, BUDGET)
        self.assertIn("total 28450 to 31040 exceeds total_cap 30000 by 1040 at the most (45 x 12 = 540); within it "
                      "if the ranges come to 16000 or less (they run from 14450 to 17040)", shown)
        self.assertNotIn("unsourced", shown)

    def test_a_window_that_only_the_long_end_breaks(self):
        shown = self.lines(DAY, WINDOW)
        self.assertIn("09:00 + 135 to 225 min ends 11:15 to 12:45, 45 min after 12:00 at the latest; within it "
                      "if the ranges come to 135 min or less (they run from 90 to 180)", shown)
        self.assertNotIn("unsourced", shown)

    def test_a_pass_shows_both_ends(self):
        self.assertIn("C1: PASS within_budget: total 28450 to 31040, within total_cap 40000",
                      self.lines(SAID.replace("30,000", "40,000"), dict(BUDGET, total_cap=40000)))
        self.assertIn("C1: PASS fits_window: ends 11:15 to 12:45, within 13:00",
                      self.lines(DAY.replace("12:00", "13:00"), dict(WINDOW, end="13:00")))

    def test_both_ends_have_to_be_the_users(self):
        self.assertIn("UNSOURCED within_budget: amounts 5000 not",
                      self.lines(SAID, dict(BUDGET, amounts=[[5000, 7500], 14000])))
        self.assertIn("UNSOURCED fits_window: segments_min 90 not", self.lines(DAY, dict(WINDOW, segments_min=[[60, 90]])))

    def test_a_unit_after_the_range_belongs_to_both_numbers(self):
        for text, low, high in (("1-2 hours", 60, 120), ("between one and two hours", 60, 120), ("2 or 3 hrs", 120, 180)):
            self.assertIn("PASS", self.lines("From 9:00 to 13:00. The talk takes %s." % text,
                                             dict(WINDOW, end="13:00", segments_min=[[low, high]])), text)
        for text in ("$6-7.5k", "$6 to 7.5 thousand", "6,000 to 7,500 dollars"):
            self.assertIn("PASS", self.lines("At most $30,000 in total, and counters run %s." % text,
                                             dict(BUDGET, amounts=[[6000, 7500]])), text)

    def test_a_unit_stays_with_its_number_when_the_first_is_larger(self):
        for text in ("$500 to $2k", "$500-$2k", "between $500 and $2k", "500 to 2k dollars", "$500 or $2k"):
            for low, high, sourced in ((500, 2000, True), (500000, 600000, False)):
                with self.subTest(text=text, low=low):
                    shown = self.lines("At most $600,000. Lighting is %s." % text,
                                       dict(BUDGET, amounts=[[low, high]], total_cap=600000))
                    self.assertEqual("UNSOURCED" not in shown, sourced, shown)
        self.assertIn("amounts 900000", self.lines("At most $1,000,000. Art is $900 to $1k.",
                                                   dict(BUDGET, amounts=[[900000, 1000000]], total_cap=1000000)))

    def test_a_reply_has_to_state_the_high_end(self):
        finish = lambda reply: self.lines(SAID, BUDGET, ("finish",), reply)
        self.assertIn("NOT_FINISHED", finish("The plan costs $28,450, within your $30,000."))
        self.assertIn("FINISH_OK", finish("The total can reach $31,040, over your $30,000 budget."))

    def test_a_range_that_is_not_one_is_refused(self):
        for amount in ([7, 6], [1], [1, 2, 3], [], [1, "2"], [True, 2], {"unit": [5, 4], "quantity": 1}):
            self.write(document(dict(BUDGET, amounts=[amount]), SAID))
            self.assertIn("CHECK_BAD_VALUE", self.run_record("validate", "--record", self.path).stdout, amount)


if __name__ == "__main__":
    unittest.main()
