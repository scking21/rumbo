"""Joining two copies of a record: the laws that let computers exchange capsules in any order."""
import copy
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import join  # noqa: E402
import record as R  # noqa: E402


def item(row_id, words, status="commitment", **extra):
    return dict({"id": row_id, "text": "Decide " + words, "quote": words, "status": status}, **extra)


def record(*items, checks=(), **extra):
    return dict({"version": 1, "objective": {"text": "Plan it", "quote": "Plan it with me."},
                 "items": list(items), "checks": list(checks)}, **extra)


def check(row_id, label, first="2027-03-01", **extra):
    return dict({"id": row_id, "kind": "before", "label": label, "first": first, "second": "2027-04-01"}, **extra)


def grow(rng, start, tag, steps):
    """A copy of start after steps random decisions on one computer."""
    rec = copy.deepcopy(start)
    for step in range(steps):
        items, move = rec["items"], rng.random()
        number = max([int(row["id"][1:]) for row in items], default=0) + 1
        if move < 0.5 or not items:
            row = item("I%d" % number, "%s words %d" % (tag, step), rng.choice(R.STATUSES))
            if items and rng.random() < 0.4:
                row["replaces"] = [rng.choice(items)["id"]]
            items.append(row)
        elif move < 0.8:
            rng.choice(items)["status"] = rng.choice(R.STATUSES)
        else:
            rec["checks"].append(check("C%d" % (len(rec["checks"]) + 1), "%s check %d" % (tag, step),
                                       refs=[rng.choice(items)["id"]]))
    return rec


def words(rec):
    return {row["quote"] for row in rec["items"]}


class JoinLaws(unittest.TestCase):
    def cases(self, count=300):
        for seed in range(count):
            rng = random.Random(seed)
            base = grow(rng, record(), "base", rng.randrange(6))
            yield seed, base, grow(rng, base, "laptop", rng.randrange(6)), grow(rng, base, "cloud", rng.randrange(6))

    def test_both_computers_reach_the_same_valid_record(self):
        for seed, base, ours, theirs in self.cases():
            with self.subTest(seed=seed):
                here, notes = join.join(ours, theirs, base)
                there, _ = join.join(theirs, ours, base)
                self.assertEqual(join.digest(here), join.digest(there))
                self.assertEqual(R.validate_record(here), [])
                self.assertEqual(words(here), words(ours) | words(theirs))
                self.assertEqual(len(here["checks"]), len(ours["checks"]) + len(theirs["checks"]) - len(base["checks"]))

    def test_joining_again_changes_nothing(self):
        for seed, base, ours, theirs in self.cases():
            with self.subTest(seed=seed):
                joined, _ = join.join(ours, theirs, base)
                self.assertEqual(join.join(joined, joined, None)[0], joined)
                self.assertEqual(join.join(joined, theirs, theirs)[0], joined)
                self.assertEqual(join.digest(join.join(theirs, joined, theirs)[0]), join.digest(joined))

    def test_a_status_is_never_invented_except_uncertain(self):
        for seed, base, ours, theirs in self.cases():
            with self.subTest(seed=seed):
                joined, notes = join.join(ours, theirs, base)
                held = {(row["quote"], row["status"]) for rec in (ours, theirs) for row in rec["items"]}
                invented = [row for row in joined["items"] if (row["quote"], row["status"]) not in held]
                self.assertTrue(all(row["status"] == "uncertain" for row in invented))
                self.assertGreaterEqual(len(notes["review"]), len(invented))

    def test_links_follow_the_decision_they_named(self):
        def named(rec):
            by_id = {row["id"]: row["quote"] for row in rec["items"]}
            return ({(row["quote"], by_id[ref]) for row in rec["items"] for ref in row.get("replaces") or []}
                    | {(row["label"], by_id[ref]) for row in rec["checks"] for ref in row.get("refs") or []})
        for seed, base, ours, theirs in self.cases():
            with self.subTest(seed=seed):
                self.assertEqual(named(join.join(ours, theirs, base)[0]), named(ours) | named(theirs))


class JoinRules(unittest.TestCase):
    base = record(item("I1", "book the hall"), item("I2", "invite forty people", "draft"))

    def changed(self, **by_id):
        rec = copy.deepcopy(self.base)
        for row in rec["items"]:
            row.update(by_id.get(row["id"], {}))
        return rec

    def test_one_sided_change_wins_with_a_shared_copy(self):
        done = self.changed(I1={"status": "done"})
        joined, notes = join.join(self.base, done, self.base)
        self.assertEqual(joined, done)
        self.assertEqual(notes, {"renamed": [], "review": []})

    def test_without_a_shared_copy_a_disagreement_is_uncertain(self):
        joined, notes = join.join(self.base, self.changed(I2={"status": "commitment"}), None)
        self.assertEqual(joined["items"][1]["status"], "uncertain")
        self.assertIn("I2: commitment on one computer, draft on the other", notes["review"][0])

    def test_two_replacements_of_one_decision_are_named(self):
        ours, theirs = copy.deepcopy(self.base), copy.deepcopy(self.base)
        ours["items"].append(item("I3", "use the library", replaces=["I1"]))
        theirs["items"].append(item("I3", "use the barn", replaces=["I1"]))
        joined, notes = join.join(ours, theirs, self.base)
        self.assertEqual([row["id"] for row in joined["items"]], ["I1", "I2", "I3", "I4"])
        self.assertEqual(len(notes["renamed"]), 1)
        self.assertIn("I1: replaced by I3 and I4", notes["review"][0])

    def test_wording_changed_on_both_needs_a_choice(self):
        ours, theirs = self.changed(I1={"text": "Hall A"}), self.changed(I1={"text": "Hall B"})
        with self.assertRaises(join.Unsettled) as caught:
            join.join(ours, theirs, self.base)
        self.assertEqual(caught.exception.lines, ["item I1"])
        self.assertEqual(join.join(ours, theirs, self.base, "there")[0]["items"][0]["text"], "Hall B")

    def test_a_different_goal_needs_a_choice(self):
        other = copy.deepcopy(self.base)
        other["objective"] = {"text": "Something else", "quote": "Do something else."}
        with self.assertRaises(join.Unsettled) as caught:
            join.join(self.base, other, None)
        self.assertEqual(caught.exception.lines, ["objective"])

    def test_outcome_checks_follow_a_renamed_check(self):
        row = {"id": "O1", "text": "Plan", "owner": "agent", "acceptance": "dates hold", "status": "runnable",
               "next_action": "check", "required_checks": ["C1"]}
        ours = record(item("I1", "x"), checks=[check("C1", "hall deposit")])
        theirs = record(item("I1", "x"), checks=[check("C1", "caterer deposit")], target="plan", outcomes=[row])
        joined, _ = join.join(ours, theirs, record(item("I1", "x")))
        self.assertEqual(R.validate_record(joined), [])
        labels = {found["id"]: found["label"] for found in joined["checks"]}
        self.assertEqual(labels[joined["outcomes"][0]["required_checks"][0]], "caterer deposit")


if __name__ == "__main__":
    unittest.main()
