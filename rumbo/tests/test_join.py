"""Joining two copies of a record: the laws that let computers exchange capsules in any order."""
import copy
import json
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


def born(*records):
    """[(record, history)] for copies that grew apart from the first record."""
    base = records[0]
    history = join.grown(base)
    return [(rec, join.grown(rec, base, history)) for rec in records]


def merge(ours, theirs, prefer=None):
    """The joined (record, history), after a trip through text as a capsule makes it, and the notes."""
    rec, history, notes = join.join(*ours, *theirs, prefer)
    text = json.loads(json.dumps(join.encode(history, rec)))
    assert join.decode(text, rec) == history, "a history changes on its way through text"
    return (rec, history), notes


class JoinLaws(unittest.TestCase):
    def cases(self, count=300):
        for seed in range(count):
            rng = random.Random(seed)
            base = grow(rng, record(), "base", rng.randrange(6))
            yield seed, born(base, grow(rng, base, "laptop", rng.randrange(6)), grow(rng, base, "cloud", rng.randrange(6)))

    def test_both_computers_reach_the_same_valid_record(self):
        for seed, (base, ours, theirs) in self.cases():
            with self.subTest(seed=seed):
                (here, history), notes = merge(ours, theirs)
                (there, other_history), _ = merge(theirs, ours)
                self.assertEqual((join.digest(here), history), (join.digest(there), other_history))
                self.assertEqual(R.validate_record(here), [])
                self.assertEqual(words(here), words(ours[0]) | words(theirs[0]))
                self.assertEqual(len(here["checks"]),
                                 len(ours[0]["checks"]) + len(theirs[0]["checks"]) - len(base[0]["checks"]))

    def test_joining_again_changes_nothing(self):
        for seed, (base, ours, theirs) in self.cases():
            with self.subTest(seed=seed):
                joined, _ = merge(ours, theirs)
                for older in (joined, theirs, ours, base):
                    again, notes = merge(joined, older)
                    self.assertEqual(again, joined)
                    self.assertEqual(notes["review"], [])
                    self.assertEqual(join.digest(merge(older, joined)[0][0]), join.digest(joined[0]))

    def test_a_status_is_never_invented_except_uncertain(self):
        for seed, (base, ours, theirs) in self.cases():
            with self.subTest(seed=seed):
                (joined, _), notes = merge(ours, theirs)
                held = {(row["quote"], row["status"]) for rec in (ours[0], theirs[0]) for row in rec["items"]}
                invented = [row for row in joined["items"] if (row["quote"], row["status"]) not in held]
                self.assertTrue(all(row["status"] == "uncertain" for row in invented))
                self.assertGreaterEqual(len(notes["review"]), len(invented))

    def test_links_follow_the_decision_they_named(self):
        def named(rec):
            by_id = {row["id"]: row["quote"] for row in rec["items"]}
            return ({(row["quote"], by_id[ref]) for row in rec["items"] for ref in row.get("replaces") or []}
                    | {(row["label"], by_id[ref]) for row in rec["checks"] for ref in row.get("refs") or []})
        for seed, (base, ours, theirs) in self.cases():
            with self.subTest(seed=seed):
                self.assertEqual(named(merge(ours, theirs)[0][0]), named(ours[0]) | named(theirs[0]))


class Computer:
    """A record, and what it was with its history when this computer last sent or received a capsule."""

    def __init__(self, name):
        self.name, self.rec, self.kept = name, record(), (None, None)

    def carry(self):
        self.kept = copy.deepcopy(self.rec), join.grown(self.rec, *self.kept)
        return self.kept

    def resume(self, capsule):
        self.kept, self.notes = merge(self.carry(), copy.deepcopy(capsule))
        self.rec = copy.deepcopy(self.kept[0])


class JoinHistories(unittest.TestCase):
    """Computers that work at the same time and swap capsules, old ones too, in any order. Only the computer
    that made a decision changes it, so its latest wording, status and replacement are known."""

    def play(self, rng, names, steps):
        computers = [Computer(name) for name in names]
        said, sent = {}, []
        for step in range(steps):
            here, move = rng.choice(computers), rng.random()
            mine = [row for row in here.rec["items"] if row["quote"].startswith(here.name)]
            if move < 0.3:
                taken = {row["id"] for row in here.rec["items"]}
                quote = "%s message %d" % (here.name, step)
                here.rec["items"].append(item(join.free_id(taken, "I0"), quote, "draft", text="as first said"))
                here.rec["checks"].append(check(join.free_id({row["id"] for row in here.rec["checks"]}, "C0"),
                                                "about " + quote, refs=[here.rec["items"][-1]["id"]]))
                said[quote] = [("as first said", "draft", None)]
            elif move < 0.6 and mine:
                row = rng.choice(mine)
                change = rng.random()
                if change < 0.5:
                    row["status"] = rng.choice(("draft", "commitment", "rejected"))
                elif change < 0.8:
                    row["text"] = rng.choice(("as first said", "reworded", "reworded again"))
                elif row.pop("replaces", None) is None:
                    older = [other["id"] for other in here.rec["items"] if other["quote"] < row["quote"]]
                    row.update({"replaces": [rng.choice(older)]} if older else {})
                said[row["quote"]].append(self.state(here.rec, row))
            elif move < 0.8:
                sent.append((here, here.carry()))
            elif sent:
                sender, capsule = rng.choice(sent)
                if sender is not here:
                    here.resume(capsule)
            yield computers, said

    def state(self, rec, row):
        quotes = {other["id"]: other["quote"] for other in rec["items"]}
        return row["text"], row["status"], [quotes[ref] for ref in row["replaces"]] if row.get("replaces") else None

    def assert_sound(self, computers, said):
        for computer in computers:
            self.assertEqual(R.validate_record(computer.rec), [])
            quotes = {row["id"]: row["quote"] for row in computer.rec["items"]}
            self.assertEqual(len(set(quotes.values())), len(quotes))
            for row in computer.rec["items"]:
                self.assertIn(self.state(computer.rec, row), said[row["quote"]])
            for row in computer.rec["checks"]:
                self.assertEqual(row["label"], "about " + quotes[row["refs"][0]])

    def test_every_decision_ends_as_its_maker_left_it(self):
        for names, steps, seeds in ((("laptop", "cloud"), 30, 300), (("laptop", "cloud", "dot", "duet"), 60, 150)):
            for seed in range(seeds):
                with self.subTest(computers=len(names), seed=seed):
                    for computers, said in self.play(random.Random(seed), names, steps):
                        self.assert_sound(computers, said)
                    for here in computers + computers:
                        for other in computers:
                            if other is not here:
                                here.resume(other.carry())
                    for computer in computers:
                        self.assertEqual({row["quote"]: self.state(computer.rec, row) for row in computer.rec["items"]},
                                         {quote: states[-1] for quote, states in said.items()})
                        self.assertEqual(computer.notes["review"], [])
                    self.assertEqual(len({join.digest(computer.rec["items"]) for computer in computers}), 1)


class JoinRules(unittest.TestCase):
    base = record(item("I1", "book the hall"), item("I2", "invite forty people", "draft"))

    def changed(self, **by_id):
        rec = copy.deepcopy(self.base)
        for row in rec["items"]:
            row.update(by_id.get(row["id"], {}))
        return rec

    def apart(self, ours, theirs, prefer=None):
        """The joined record and notes of two copies that grew from self.base."""
        _, ours, theirs = born(self.base, ours, theirs)
        (joined, _), notes = merge(ours, theirs, prefer)
        return joined, notes

    def strangers(self, ours, theirs):
        """The joined record of two that never shared a copy."""
        return merge((ours, join.grown(ours)), (theirs, join.grown(theirs)))[0][0]

    def test_two_decisions_from_one_message_are_both_kept(self):
        said = "Use oak and keep the sink."
        ours, theirs = record(item("I1", said, text="Use oak")), record(item("I1", said, text="Keep the sink"))
        joined = self.strangers(ours, theirs)
        self.assertEqual({row["text"] for row in joined["items"]}, {"Use oak", "Keep the sink"})
        self.assertEqual(join.digest(joined), join.digest(self.strangers(theirs, ours)))

    def test_equal_words_that_replace_different_items_stay_two_decisions(self):
        ours, theirs = copy.deepcopy(self.base), copy.deepcopy(self.base)
        ours["items"].append(item("I3", "Yes, that one.", replaces=["I1"]))
        theirs["items"].append(item("I3", "Yes, that one.", replaces=["I2"]))
        joined, _ = self.apart(ours, theirs)
        self.assertEqual(sorted(row["replaces"] for row in joined["items"][2:]), [["I1"], ["I2"]])

    def test_equal_checks_on_different_items_are_both_kept(self):
        cap = [{"id": "C1", "kind": "within_budget", "amounts": [40, 50], "total_cap": 100, "refs": ["I1"]}]
        joined = self.strangers(*(record(item("I1", quote), checks=cap) for quote in ("Tiles.", "Paint.")))
        said = {row["id"]: row["quote"] for row in joined["items"]}
        self.assertEqual({said[row["refs"][0]] for row in joined["checks"]}, {"Tiles.", "Paint."})

    def test_a_row_recorded_twice_with_every_value_equal_is_one(self):
        ours, theirs = record(item("I1", "use oak")), record(item("I4", "use oak"))
        ours["checks"], theirs["checks"] = [check("C1", "x", refs=["I1"])], [check("C2", "x", refs=["I4"])]
        joined = self.strangers(ours, theirs)
        self.assertEqual((len(joined["items"]), len(joined["checks"])), (1, 1))
        self.assertEqual(joined["checks"][0]["refs"], [joined["items"][0]["id"]])

    def test_one_sided_change_wins(self):
        done = self.changed(I1={"status": "done"})
        joined, notes = self.apart(self.base, done)
        self.assertEqual((joined, notes["renamed"], notes["review"]), (done, [], []))

    def test_a_status_changed_on_both_is_uncertain(self):
        joined, notes = self.apart(self.changed(I2={"status": "rejected"}), self.changed(I2={"status": "commitment"}))
        self.assertEqual(joined["items"][1]["status"], "uncertain")
        self.assertIn("I2: commitment on one computer, rejected on the other", notes["review"][0])

    def test_an_approval_does_not_pass_to_words_it_was_not_given_for(self):
        joined, notes = self.apart(self.changed(I2={"text": "Invite eighty people"}), self.changed(I2={"status": "commitment"}))
        self.assertEqual((joined["items"][1]["text"], joined["items"][1]["status"]), ("Invite eighty people", "uncertain"))
        self.assertIn("I2: its words changed on one computer and its status on the other", notes["review"][0])

    def test_two_replacements_of_one_decision_are_named(self):
        ours, theirs = copy.deepcopy(self.base), copy.deepcopy(self.base)
        ours["items"].append(item("I3", "use the library", replaces=["I1"]))
        theirs["items"].append(item("I3", "use the barn", replaces=["I1"]))
        joined, notes = self.apart(ours, theirs)
        self.assertEqual([row["id"] for row in joined["items"]], ["I1", "I2", "I3", "I4"])
        self.assertEqual(len(notes["renamed"]), 1)
        self.assertIn("I1: replaced by I3 and I4", notes["review"][0])

    def test_wording_changed_on_both_needs_a_choice(self):
        ours, theirs = self.changed(I1={"text": "Hall A"}), self.changed(I1={"text": "Hall B"})
        with self.assertRaises(join.Unsettled) as caught:
            self.apart(ours, theirs)
        self.assertEqual(caught.exception.lines, ["item I1"])
        self.assertEqual(self.apart(ours, theirs, "there")[0]["items"][0]["text"], "Hall B")

    def test_a_different_goal_needs_a_choice(self):
        other = dict(self.base, objective={"text": "Something else", "quote": "Do something else."})
        with self.assertRaises(join.Unsettled) as caught:
            self.strangers(self.base, other)
        self.assertEqual(caught.exception.lines, ["objective"])

    def test_outcome_links_follow_renamed_rows(self):
        def outcome(name, item_id):
            return {"id": "O1", "text": name, "owner": "agent", "acceptance": "dates hold", "status": "runnable",
                    "next_action": "check", "required_checks": ["C1"], "source_check": {"source_ref": item_id}}
        ours, theirs = (record(item("I1", name, scope="O1"), checks=[check("C1", name)], outcomes=[outcome(name, "I1")])
                        for name in ("hall", "caterer"))
        joined = self.strangers(ours, theirs)
        items, checks = ({row["id"]: row for row in joined[kind]} for kind in ("items", "checks"))
        self.assertEqual(len({row["id"] for row in joined["outcomes"]}), 2)
        for row in joined["outcomes"]:
            source = items[row["source_check"]["source_ref"]]
            self.assertEqual((source["quote"], source["scope"]), (row["text"], row["id"]))
            self.assertEqual(checks[row["required_checks"][0]]["label"], row["text"])

    def test_a_decision_both_hold_keeps_its_id_and_a_new_one_moves(self):
        renamed = 0
        for number in range(20):
            mine, theirs = record(item("I1", "mine %d" % number)), record(item("I1", "theirs %d" % number))
            mine, theirs = (mine, join.grown(mine)), (theirs, join.grown(theirs))
            merged, _ = merge(mine, theirs)
            known = [row["id"] for row in merged[0]["items"] if row["quote"].startswith("theirs")]
            renamed += known == ["I2"]
            more = record(*theirs[0]["items"], item("I2", "new here"))
            joined, _ = merge(merged, (more, join.grown(more, *theirs)))
            self.assertEqual([row["id"] for row in joined[0]["items"] if row["quote"].startswith("theirs")], known)
        self.assertGreater(renamed, 0)

    def test_rows_recorded_twice_then_changed_apart_keep_every_link(self):
        one, two = record(item("I1", "use oak")), record(item("I1", "use oak"), item("I2", "keep the sink"))
        one, two = (one, join.grown(one)), (two, join.grown(two))
        merged, _ = merge(one, two)
        reworded = copy.deepcopy(two[0])
        reworded["items"][0]["text"] = "Use oak for the doors"
        both, _ = merge(one, (reworded, join.grown(reworded, *two)))
        self.assertEqual(len(both[0]["items"]), 3)
        for ours, theirs in ((merged, both), (both, merged)):
            (joined, history), _ = merge(ours, theirs)
            self.assertEqual(sorted(row["text"] for row in joined["items"]),
                             ["Decide keep the sink", "Decide use oak", "Use oak for the doors"])
            names = [min(marks["born"]) for marks in history["rows"]["items"].values()]
            self.assertEqual(len(set(names)), 3)

    def test_a_field_taken_out_reaches_the_other_computer(self):
        with_target = dict(self.base, target="plan")
        _, ours, theirs = born(with_target, dict(self.base, objective={"text": "Go", "quote": "Go on."}), with_target)
        theirs = theirs[0], join.decode(join.encode(theirs[1], theirs[0]), theirs[0])
        self.assertNotIn("target", merge(ours, theirs)[0][0])
        after, _ = merge(ours, ours)
        self.assertNotIn("target", merge(theirs, after)[0][0])

    def test_each_computers_order_holds(self):
        ours, theirs = (copy.deepcopy(self.base) for _ in range(2))
        ours["items"] += [item("I9", "nine"), item("I3", "three")]
        theirs["items"] += [item("I5", "five"), item("I4", "four")]
        quotes = [row["quote"] for row in self.apart(ours, theirs)[0]["items"]]
        self.assertEqual(quotes, ["book the hall", "invite forty people", "five", "four", "nine", "three"])
        self.assertEqual(quotes, [row["quote"] for row in self.apart(theirs, ours)[0]["items"]])

    def test_a_clone_of_a_computer_making_the_same_change_makes_one_edit(self):
        done = self.changed(I1={"status": "done"})
        _, one, other = born(self.base, done, copy.deepcopy(done))
        self.assertEqual(one, other)

    def test_a_history_that_does_not_fit_is_refused(self):
        rec, history = born(self.base)[0]
        good = join.encode(history, rec)
        self.assertEqual(good["rows"], {})
        for bad in (dict(good, edits=["x"]), dict(good, rows={"items": {"I1": {"at": 7}}}),
                    dict(good, rows={"items": {"I1": {"status": True}}}), dict(good, edits=[])):
            with self.assertRaises(ValueError):
                join.decode(bad, rec)


if __name__ == "__main__":
    unittest.main()
