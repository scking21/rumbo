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


class Computer:
    """A record and the copies it sent or received, as cloud.py keeps them."""

    def __init__(self, name):
        self.name, self.rec, self.copies = name, record(), {}

    def keep(self, rec, seen):
        self.copies.pop(join.name(rec), None)
        self.copies = dict([(join.name(rec), (copy.deepcopy(rec), seen))] + list(self.copies.items())[:15])

    def carry(self):
        self.keep(self.rec, join.history(self.copies))
        return copy.deepcopy(self.rec), join.history(self.copies)

    def resume(self, theirs, seen):
        self.carry()
        if join.name(theirs) not in join.history(self.copies):
            self.rec, _notes = join.join(self.rec, theirs, join.common(self.copies, seen))
            self.keep(theirs, seen)


class JoinHistories(unittest.TestCase):
    """Computers that work at the same time and swap capsules, old ones too, in any order. Only the computer
    that made a decision changes its status, so what each copy may say about it is known."""

    def play(self, rng, names, steps):
        computers = [Computer(name) for name in names]
        said, sent = {}, []
        for step in range(steps):
            here, move = rng.choice(computers), rng.random()
            mine = [row for row in here.rec["items"] if row["text"].startswith(here.name)]
            if move < 0.35:
                taken = {row["id"] for row in here.rec["items"]}
                text = "%s decision %d" % (here.name, step)
                said_once = "A message with several decisions, number %d" % (step // 8)
                here.rec["items"].append(item(join._free_id(taken, "I0"), said_once, "draft", text=text))
                here.rec["checks"].append(check(join._free_id({row["id"] for row in here.rec["checks"]}, "C0"),
                                                "about " + text, refs=[here.rec["items"][-1]["id"]]))
                said[text] = ["draft"]
            elif move < 0.6 and mine:
                row = rng.choice(mine)
                row["status"] = rng.choice([status for status in ("draft", "commitment", "done") if status != row["status"]])
                said[row["text"]].append(row["status"])
            elif move < 0.8:
                sent.append((here, here.carry()))
            elif sent:
                sender, capsule = rng.choice(sent)
                if sender is not here:
                    here.resume(*copy.deepcopy(capsule))
            yield computers, said

    def assert_sound(self, computers, said):
        for computer in computers:
            self.assertEqual(R.validate_record(computer.rec), [])
            texts = {row["id"]: row["text"] for row in computer.rec["items"]}
            self.assertEqual(len(set(texts.values())), len(texts))
            for row in computer.rec["items"]:
                self.assertIn(row["status"], said[row["text"]] + ["uncertain"])
            for row in computer.rec["checks"]:
                self.assertEqual(row["label"], "about " + texts[row["refs"][0]])

    def test_two_computers_end_with_each_decision_as_its_maker_left_it(self):
        for seed in range(300):
            with self.subTest(seed=seed):
                for computers, said in self.play(random.Random(seed), ("laptop", "cloud"), 25):
                    self.assert_sound(computers, said)
                laptop, cloud = computers
                cloud.resume(*laptop.carry())
                laptop.resume(*cloud.carry())
                self.assert_sound(computers, said)
                self.assertEqual({row["text"] for row in laptop.rec["items"]}, set(said))
                for row in laptop.rec["items"]:
                    statuses = said[row["text"]]
                    if row["status"] == "uncertain":
                        self.assertLess(len(set(statuses)), len(statuses), "never set back, so never in doubt")
                    else:
                        self.assertEqual(row["status"], statuses[-1])
                self.assertEqual(join.digest(laptop.rec), join.digest(cloud.rec))

    def test_no_change_reaches_another_decision_among_four_computers(self):
        for seed in range(150):
            with self.subTest(seed=seed):
                for computers, said in self.play(random.Random(seed), ("laptop", "cloud", "dot", "duet"), 40):
                    self.assert_sound(computers, said)


class JoinRules(unittest.TestCase):
    base = record(item("I1", "book the hall"), item("I2", "invite forty people", "draft"))

    def changed(self, **by_id):
        rec = copy.deepcopy(self.base)
        for row in rec["items"]:
            row.update(by_id.get(row["id"], {}))
        return rec

    def test_a_change_follows_its_decision_after_the_other_computer_renamed_it(self):
        laptop, cloud = record(item("I1", "use oak")), record(item("I1", "use pine"))
        merged, notes = join.join(cloud, laptop)
        self.assertEqual(len(notes["renamed"]), 1)
        done = record(item("I1", "use oak", "done"))
        joined, _ = join.join(done, merged, laptop)
        self.assertEqual({row["quote"]: row["status"] for row in joined["items"]},
                         {"use oak": "done", "use pine": "commitment"})
        self.assertEqual({row["quote"]: row["id"] for row in joined["items"]},
                         {row["quote"]: row["id"] for row in merged["items"]})

    def test_two_decisions_from_one_message_are_both_kept(self):
        said = "Use oak and keep the sink."
        ours, theirs = record(item("I1", said, text="Use oak")), record(item("I1", said, text="Keep the sink"))
        joined, _ = join.join(ours, theirs, record())
        self.assertEqual({row["text"] for row in joined["items"]}, {"Use oak", "Keep the sink"})
        self.assertEqual(join.digest(joined), join.digest(join.join(theirs, ours, record())[0]))

    def test_equal_checks_on_different_items_are_both_kept(self):
        cap = [{"id": "C1", "kind": "within_budget", "amounts": [40, 50], "total_cap": 100, "refs": ["I1"]}]
        ours, theirs = (record(item("I1", quote), checks=cap) for quote in ("Tiles at most 100.", "Paint at most 100."))
        joined, _ = join.join(ours, theirs, record())
        said = {row["id"]: row["quote"] for row in joined["items"]}
        self.assertEqual({said[row["refs"][0]] for row in joined["checks"]}, {"Tiles at most 100.", "Paint at most 100."})
        self.assertTrue(join.holds(joined, ours) and join.holds(joined, theirs))

    def test_unlabelled_checks_with_other_values_are_both_kept(self):
        def budget(row_id, cap):
            return {"id": row_id, "kind": "within_budget", "amounts": [5], "total_cap": cap}
        joined, _ = join.join(record(checks=[budget("C1", 100)]), record(checks=[budget("C2", 20)]))
        self.assertEqual([row["total_cap"] for row in joined["checks"]], [100, 20])
        joined, _ = join.join(record(checks=[budget("C1", 100)]), record(checks=[budget("C1", 20)]))
        self.assertEqual({row["total_cap"] for row in joined["checks"]}, {100, 20})
        joined, _ = join.join(record(checks=[budget("C1", 100)]), record(checks=[budget("C2", 100)]))
        self.assertEqual([row["id"] for row in joined["checks"]], ["C2"])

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
