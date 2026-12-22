"""finishes_by with a limit on how many tasks run at the same time, checked against brute force."""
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
from test_schedule_ranges import random_check  # noqa: E402

KITCHEN = {"id": "C1", "kind": "finishes_by", "start": "2027-10-11", "due": "2027-10-29", "rule": "by",
           "tasks": [{"id": "paint", "workdays": 6}, {"id": "floor", "workdays": 8},
                     {"id": "trim", "workdays": 5, "after": ["paint"]}]}


def soonest(check, end):
    """The earliest finish of all, found by trying every set of tasks to start on every workday."""
    tasks = [(record._ends(task["workdays"])[end], [other["id"] for other in check["tasks"]], task) for task in check["tasks"]]
    off = set(check.get("days_off", []))
    states = {tuple(length for length, _, _ in tasks)}
    day = datetime.date.fromisoformat(check["start"])
    while True:
        if day.weekday() < check.get("workweek", 5) and day.isoformat() not in off:
            reached = set()
            for left in states:
                running = [n for n, (length, _, _) in enumerate(tasks) if 0 < left[n] < length]
                ready = [n for n, (length, ids, task) in enumerate(tasks)
                         if left[n] == length and task.get("not_before", "") <= day.isoformat()
                         and all(left[ids.index(name)] == 0 for name in task.get("after", []))]
                for size in range(min(len(ready), check["at_once"] - len(running)) + 1):
                    for begun in itertools.combinations(ready, size):
                        reached.add(tuple(days - (n in running or n in begun) for n, days in enumerate(left)))
            if any(not any(left) for left in reached):
                return day.isoformat()
            states = reached
        day += datetime.timedelta(days=1)


class AtOnceMath(unittest.TestCase):
    def test_the_finish_is_the_earliest_of_every_order(self):
        late = shorter = 0
        for seed in range(250):
            rng = random.Random(seed)
            check = dict(random_check(rng), at_once=rng.randrange(1, 4))
            with self.subTest(seed=seed):
                plan = record.schedule_forecast(check)
                last = datetime.date.fromisoformat(check["due"]) - datetime.timedelta(days=check["rule"] == "before")
                self.assertEqual(plan["finish"], soonest(check, 1))
                self.assertEqual(plan["margin_workdays"] >= 0, plan["finish"] <= last.isoformat())
                for name, day in plan.get("start_by", {}).items():
                    moved = json.loads(json.dumps(check))
                    next(task for task in moved["tasks"] if task["id"] == name)["not_before"] = day
                    self.assertLessEqual(soonest(moved, 1), last.isoformat())
                if plan["margin_workdays"] < 0:
                    late += 1
                    if plan.get("on_time_if"):
                        shorter += 1
                        saved = json.loads(json.dumps(check))
                        order = plan.get("on_time_order", plan["order"])
                        for row in plan["on_time_if"]:
                            next(task for task in saved["tasks"] if task["id"] == row["id"])["workdays"] = row["workdays"]
                        for lane in {row["slot"] for row in order}:
                            queue = [row["id"] for row in order if row["slot"] == lane]
                            for before, name in zip(queue, queue[1:]):
                                task = next(task for task in saved["tasks"] if task["id"] == name)
                                task["after"] = task.get("after", []) + [before]
                        self.assertLessEqual(soonest(saved, 1), last.isoformat())
                    else:
                        self.assertTrue(plan["proved"])
                        self.assertGreater(soonest(check, 0), last.isoformat())
        self.assertGreater(late, 50)
        self.assertGreater(shorter, 10)

    def test_no_day_holds_more_tasks_than_allowed(self):
        rng = random.Random(7)
        check = dict(KITCHEN, at_once=3, due="2029-10-29", tasks=[
            {"id": "t%d" % n, "workdays": rng.randrange(1, 12), "after": ["t%d" % rng.randrange(n)] if n % 3 else []}
            for n in range(200)])
        began = time.time()
        plan = record.schedule_forecast(check)
        self.assertLess(time.time() - began, 5)
        for row in plan["order"]:
            self.assertLessEqual(sum(other["start"] <= row["start"] <= other["finish"] for other in plan["order"]), 3)


class AtOnceCheck(Project):
    WORDS = ("Start October 11, 2027, done by October 29, 2027. Paint 6 days, floor 8 days, "
             "trim 5 days after the paint. ")

    def check(self, words, **values):
        self.write(document(dict(KITCHEN, refs=["I1"], **values), self.WORDS + words))
        return self.run_record("check", "--record", self.path).stdout

    def test_a_plan_that_fits_only_side_by_side_is_late_for_one_person(self):
        self.assertNotIn("FAIL", self.check(""))
        alone = self.check("I am doing it alone.", at_once=1)
        self.assertIn("FAIL", alone)
        self.assertIn("finishes 2027-11-04, 4 workdays late for 2027-10-29 (must finish by it); "
                      "critical path with 1 at once paint -> floor -> trim", alone)
        self.assertNotIn("another order", alone)

    def test_the_number_comes_from_the_users_words(self):
        for count, words, sourced in ((1, "I am doing it alone.", True), (1, "Just me, one task at a time.", True),
                                      (1, "I can't do it alone.", False), (1, "There is one bathroom.", False),
                                      (1, "Should I do it alone?", False), (1, "Nobody works alone.", False),
                                      (2, "Two of us are working on it.", True), (2, "It rained for 2 days.", False),
                                      (2, "Not two, just me.", False), (1, "Not two, just me.", True),
                                      (2, "We can't get two crews.", False), (2, "It needs 2 coats.", False),
                                      (1, "It is just me, so no rush.", True), (2, "My brother and I do it.", True),
                                      (2, "We can do two rooms at a time.", True), (3, "I hired 3 painters.", True),
                                      (4, "A crew of four.", True), (3, "3 people can't come.", False),
                                      (3, "Two of us are working on it.", False)):
            with self.subTest(words=words, count=count):
                self.assertEqual("at_once %d" % count not in self.check(words, at_once=count), sourced)

    def test_a_count_that_is_none_is_refused(self):
        for bad in (0, -1, 101, 1.5, "2", True, None, [1, 2]):
            with self.subTest(bad=bad):
                self.assertIn("checks[0].at_once: CHECK_BAD_VALUE", self.check("", at_once=bad))

    def test_slip_tries_another_number_of_people(self):
        self.check("I am doing it alone.", at_once=1)
        tried = self.run_record("slip", "--record", self.path, "C1", "--set", "at_once=2").stdout
        self.assertIn("what-if  finish 2027-10-25, margin +4 workdays, on time", tried)
        self.assertEqual(self.run_record("slip", "--record", self.path, "C1", "--set", "at_once=0").returncode, 2)

    def test_a_saving_that_needs_another_order_names_it(self):
        check = dict(KITCHEN, start="2027-01-01", due="2027-01-15", rule="before", workweek=7, at_once=1, tasks=[
            {"id": "a", "workdays": 3}, {"id": "b", "workdays": [3, 5]},
            {"id": "c", "workdays": [8, 11], "not_before": "2027-01-06"}])
        plan = record.schedule_forecast(check)
        self.assertEqual([row["id"] for row in plan["order"]], ["b", "c", "a"])
        self.assertEqual([row["id"] for row in plan["on_time_order"]], ["a", "b", "c"])
        self.assertIn("c takes 8 instead of 11, in another order (see explain)", record.evaluate_check(check)[1])

    def test_a_late_order_that_is_not_proved_best_says_so(self):
        rng = random.Random(4)
        size, slots = rng.randrange(9, 16), rng.choice((2, 3, 4))
        tasks = [{"id": "t%d" % n, "workdays": rng.randrange(1, 12),
                  "after": ["t%d" % rng.randrange(n)] if n and rng.random() < 0.6 else []} for n in range(size)]
        for due, said in (("2027-11-02", False), ("2027-11-01", True), ("2027-10-29", False)):
            detail = record.evaluate_check(dict(KITCHEN, at_once=slots, tasks=tasks, due=due))[1]
            with self.subTest(due=due):
                self.assertEqual("late for " + due in detail, due != "2027-11-02")
                self.assertEqual("in the best order found (another order might be on time)" in detail, said)


if __name__ == "__main__":
    unittest.main()
