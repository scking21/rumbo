"""finishes_by with duration ranges, whole weeks and longer work weeks, checked against brute force."""
import datetime
import itertools
import json
import os
import random
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import record  # noqa: E402
from test_finishes_by import Project, document  # noqa: E402

START = datetime.date(2027, 10, 11)


def walk(check, lengths):
    """The finish date by stepping through the calendar one day at a time."""
    off = set(check.get("days_off", []))

    def works(day):
        return day.weekday() < check.get("workweek", 5) and day.isoformat() not in off

    ends = {}
    for task in check["tasks"]:  # generated in dependency order
        day = max([datetime.date.fromisoformat(task.get("not_before", check["start"])),
                   datetime.date.fromisoformat(check["start"])]
                  + [ends[name] + datetime.timedelta(days=1) for name in task.get("after", [])])
        left = lengths[task["id"]]
        while True:
            left -= works(day)
            if not left:
                break
            day += datetime.timedelta(days=1)
        ends[task["id"]] = day
    return max(ends.values()).isoformat()


def random_check(rng):
    tasks = []
    for number in range(rng.randrange(1, 6)):
        low = rng.randrange(1, 5)
        high = low + rng.choice((0, 0, 1, 2, 3))
        task = {"id": "t%d" % number, "workdays": low if low == high else [low, high]}
        after = [other["id"] for other in tasks if rng.random() < 0.5]
        if after:
            task["after"] = after
        if rng.random() < 0.25:
            task["not_before"] = (START + datetime.timedelta(days=rng.randrange(14))).isoformat()
        tasks.append(task)
    check = {"id": "C1", "kind": "finishes_by", "start": START.isoformat(), "rule": rng.choice(("by", "before")),
             "due": (START + datetime.timedelta(days=rng.randrange(1, 24))).isoformat(), "tasks": tasks}
    if rng.random() < 0.6:
        check["workweek"] = rng.choice((5, 6, 7))
    if rng.random() < 0.4:
        check["days_off"] = [(START + datetime.timedelta(days=rng.randrange(20))).isoformat() for _ in range(3)]
    return check


class RangeMath(unittest.TestCase):
    def test_each_task_can_start_on_its_last_day_and_no_later(self):
        tried = 0
        for seed in range(400):
            check = random_check(random.Random(seed))
            plan = record.schedule_forecast(check)
            lengths = {task["id"]: record._ends(task["workdays"])[1] for task in check["tasks"]}
            last = datetime.date.fromisoformat(check["due"]) - datetime.timedelta(days=check["rule"] == "before")
            self.assertEqual("start_by" in plan, plan["margin_workdays"] >= 0)
            for number, (name, day) in enumerate(plan.get("start_by", {}).items()):
                with self.subTest(seed=seed, task=name):
                    place = [task["id"] for task in check["tasks"]].index(name)
                    later = datetime.date.fromisoformat(day) + datetime.timedelta(days=1)
                    while later.weekday() >= check.get("workweek", 5) or later.isoformat() in check.get("days_off", []):
                        later += datetime.timedelta(days=1)
                    for start, on_time in ((day, True), (later.isoformat(), False)):
                        moved = json.loads(json.dumps(check))
                        moved["tasks"][place]["not_before"] = start
                        self.assertEqual(walk(moved, lengths) <= last.isoformat(), on_time)
                    tried += 1
        self.assertGreater(tried, 200)

    def test_every_outcome_of_a_range_against_brute_force(self):
        verdicts = {"safe": 0, "late": 0, "depends": 0}
        for seed in range(400):
            check = random_check(random.Random(seed))
            with self.subTest(seed=seed):
                self.assertEqual(record._validate_finishes_by("c", check), [])
                plan = record.schedule_forecast(check)
                names = [task["id"] for task in check["tasks"]]
                spans = [range(low, high + 1) for low, high in (record._ends(task["workdays"]) for task in check["tasks"])]
                finishes = {lengths: walk(check, dict(zip(names, lengths))) for lengths in itertools.product(*spans)}
                self.assertEqual(plan["finish"], max(finishes.values()))
                self.assertEqual(plan.get("earliest", plan)["finish"], min(finishes.values()))

                def on_time(finish):
                    return finish < check["due"] or (check["rule"] == "by" and finish == check["due"])
                safe = [lengths for lengths, finish in finishes.items() if on_time(finish)]
                self.assertEqual(record.evaluate_check(check)[0], len(safe) == len(finishes))
                if "earliest" not in plan:
                    continue
                self.assertEqual(plan["on_time_if"] is None, not safe)
                if safe:
                    most = tuple(span[-1] for span in spans)
                    saved = dict(zip(names, most))
                    saved.update({row["id"]: row["workdays"] for row in plan["on_time_if"]})
                    self.assertTrue(on_time(finishes[tuple(saved.values())]))
                    self.assertEqual(sum(most) - sum(saved.values()), min(sum(most) - sum(row) for row in safe))
                verdicts["safe" if len(safe) == len(finishes) else "depends" if safe else "late"] += 1
        self.assertTrue(all(count >= 20 for count in verdicts.values()), verdicts)


WORDS = ("Start October 11, 2027 and be done by October 25, 2027. Demo takes 3 to 5 days, then rough-in is a week, "
         "then cabinets take 2-3 days.")


def ranged(**extra):
    return dict({"id": "C1", "kind": "finishes_by", "label": "kitchen", "start": "2027-10-11", "due": "2027-10-25",
                 "rule": "by", "tasks": [{"id": "demo", "workdays": [3, 5]},
                                         {"id": "rough", "workdays": 5, "after": ["demo"]},
                                         {"id": "cab", "workdays": [2, 3], "after": ["rough"]}], "refs": ["I1"]}, **extra)


class RangeWords(Project):
    def test_a_plan_that_may_be_late_says_what_it_depends_on(self):
        self.write(document(ranged(), WORDS.replace("rough-in is a week", "rough-in takes a week")))
        result = self.run_record("check", "--record", self.path)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(),
                         "C1: FAIL finishes_by kitchen: finishes 2027-10-22 to 2027-10-27, 2 workdays late for 2027-10-25 "
                         "(must finish by it) at the latest; on time if, for example, demo takes 3 instead of 5; "
                         "critical path demo -> rough -> cab")

    def test_a_plan_safe_at_its_slowest_passes(self):
        passed, detail = record.evaluate_check(ranged(due="2027-10-27"))
        self.assertTrue(passed)
        self.assertIn("finishes 2027-10-22 to 2027-10-27, 0 workdays to spare by 2027-10-27 at the latest", detail)

    def test_a_plan_late_at_its_fastest_says_so(self):
        passed, detail = record.evaluate_check(ranged(due="2027-10-20"))
        self.assertFalse(passed)
        self.assertIn("late even with every task at its fewest days", detail)

    def test_a_due_date_before_the_start_is_late_not_an_error(self):
        self.assertIn("late even with every task", record.evaluate_check(ranged(due="2027-10-01"))[1])

    def test_a_longer_week_finishes_sooner(self):
        self.assertEqual([record.schedule_forecast(ranged(workweek=week))["finish"] for week in (5, 6, 7)],
                         ["2027-10-27", "2027-10-25", "2027-10-23"])

    def test_bad_ranges_and_weeks_are_refused(self):
        for days in ([5, 3], [0, 3], [3], [1, 2, 3], ["3", 5], [3, True], 0, "3"):
            check = ranged()
            check["tasks"][0]["workdays"] = days
            self.assertTrue(record._validate_finishes_by("c", check), days)
        for week in (4, 8, "6", True, 5.0, None):
            self.assertTrue(record._validate_finishes_by("c", ranged(workweek=week)), week)

    def test_the_words_that_source_a_length(self):
        for days, week, words, sourced in (
                (3, 5, "3 to 5 days", True), (5, 5, "3-5 days", True), (4, 5, "3 to 5 days", False),
                (30, 5, "six weeks", True), (36, 6, "6 weeks", True), (30, 6, "6 weeks", False),
                (6, 5, "6 weeks", False), (6, 5, "6 weeks, and 6 days for paint", True),
                (10, 5, "2 to 3 weeks", True), (15, 5, "2 to 3 weeks", True), (2, 5, "2 to 3 weeks", False),
                (10, 5, "a two-week job", True), (5, 5, "it takes a week", True), (5, 5, "we meet once a week", False),
                (5, 5, "1 week", True), (20, 5, "four working weeks", True),
                (25, 5, "1.5 weeks", False), (25, 5, "6.5 weeks", False), (10, 5, "1/2 week", False),
                (10, 5, "1 1/2 weeks", False), (5, 5, "one and a half weeks", False), (10, 5, "two and half weeks", False),
                (25, 5, "5\u00bd weeks", False), (5, 5, "half a week", False),
                (5, 5, "it takes a week and a half", False), (10, 5, "two weeks and a half", False),
                (5, 5, "it takes a week and two days", False), (5, 5, "it takes a week plus two days", False),
                (25, 5, "1,5 weeks", False), (30, 5, "Paint, 6 weeks", True), (10, 5, "two weeks and then paint", True), (10, 5, "it takes 2 weeks.", True)):
            with self.subTest(days=days, week=week, words=words):
                self.assertEqual(record._is_workdays_sourced(days, week, words), sourced)

    def test_the_words_that_source_a_work_week(self):
        for week, words, sourced in (
                (6, "they work six days a week", True), (6, "a 6-day week", True), (6, "Monday to Saturday", True),
                (6, "they work Saturdays", True), (6, "no Saturdays", False), (6, "they don't work Saturdays", False),
                (6, "Saturdays are off", False), (6, "the 6 weeks after", False), (7, "seven days a week", True),
                (7, "they never work weekends", False), (7, "we work every day", True), (7, "I call them every day", False), (5, "Mon-Fri", True),
                (6, "demo takes 6 days", False), (7, "Nobody works weekends.", False), (6, "We skip Saturdays.", False),
                (6, "Saturdays we don't work.", False), (6, "Saturdays aren't work days.", False),
                (6, "Can they work Saturdays?", False), (6, "It would be faster if they worked Saturdays.", False),
                (7, "they work every day except Sundays", False), (6, "they work every day except Sundays", True),
                (7, "working every day but Sunday", False), (6, "working every day but Sunday", True),
                (6, "Six days a week, Sundays off.", True), (6, "They work Saturdays but not Sundays.", True),
                (6, "Monday to Friday, never on Sundays", False), (6, "Nobody minds. They work Saturdays.", True),
                (6, "We stopped working Saturdays.", False), (6, "The crew refuses to work Saturdays.", False),
                (6, "Saturdays are impossible.", False), (7, "We stopped working weekends.", False),
                (7, "I only work on it weekends.", False), (7, "I work weekends.", False), (7, "weekends included", True),
                (6, "They work Saturdays, no problem.", True), (6, "No, they work Saturdays.", True),
                (6, "The crew works Saturdays too.", True), (6, "We're working Saturdays.", True),
                (6, "We'll work Saturdays.", True), (6, "I doubt they work Saturdays.", False),
                (6, "Unlikely they work six days a week.", False), (6, "Possibly they work Saturdays.", False),
                (7, "Monday through Friday and Sundays, but never Saturdays", False), (7, "Sundays too", False),
                (7, "The job ends too late", False), (7, "They work weekends too.", True), (6, "Nobody works Saturdays.", False),
                (6, "Working six days a week is too much.", False), (6, "I never said they work Saturdays.", False)):
            with self.subTest(week=week, words=words):
                self.assertEqual(record._is_week_sourced(week, words), sourced)

    def test_long_runs_do_not_slow_the_reading(self):
        started = time.perf_counter()
        for run in ("-", " ", "a-", "6 ", "6-", "to ", "not ", "days ", "6 days -", "weeks "):
            text = run * (20000 // len(run)) + "x"
            record._is_workdays_sourced(30, 5, text)
            for week in (5, 6, 7):
                record._is_week_sourced(week, text)
        self.assertLess(time.perf_counter() - started, 5)

    def test_an_assumed_work_week_is_named(self):
        self.write(document(ranged(workweek=7), WORDS))
        result = self.run_record("check", "--record", self.path)
        self.assertIn("workweek 7", result.stdout)

    def test_a_longer_work_week_is_named_in_the_line(self):
        for week, said in ((None, "critical path demo"), (6, "critical path, working Saturdays, demo"),
                           (7, "critical path, working every day, demo")):
            check = ranged(due="2028-01-20", **({"workweek": week} if week else {}))
            self.assertIn(said, record.evaluate_check(check)[1])

    def test_slip_takes_a_range(self):
        self.write(document(ranged(due="2027-10-27"), WORDS))
        result = self.run_record("slip", "--record", self.path, "C1", "--set", "demo.workdays=4-7")
        self.assertIn("what-if  finish 2027-10-25 to 2027-10-29, margin -2 workdays, late", result.stdout)


if __name__ == "__main__":
    unittest.main()
