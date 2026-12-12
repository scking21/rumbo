"""A budget that fails only with the agent's own amounts says so (0.3.43).

In a long live run (eval case 14), three of four final budgets on 0.3.31 and
haiku's again on 0.3.33 said the plan was over the user's $10,500, while the
user's own figures came to $10,204. The overage came from lines the agents
priced themselves: marketing, insurance, a contingency. The source check
already called those amounts unsourced, but a failing line did not say that
the total was over only because of them. Now it does, with the total without
them, and the Stop gate treats that as a problem of its own.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402

OBJECTIVE = "Help me budget the conference."
WORDS = ("The board's total is $10,500 and no line can go over $4,000. Lunch is $3,510, coffee is $1,300, "
         "the dinner is $45 a head for 50 guests, and the keynote's travel is $1,500.")


def document(amounts, total_cap=10500, item_cap=None, words=WORDS):
    check = {"id": "C1", "kind": "within_budget", "label": "conference budget", "amounts": amounts,
             "total_cap": total_cap, "refs": ["I1"]}
    if item_cap is not None:
        check["item_cap"] = item_cap
    return {"version": 1, "objective": {"text": "Conference", "quote": OBJECTIVE},
            "items": [{"id": "I1", "text": "Costs", "quote": words, "status": "commitment"}], "checks": [check]}


def line(doc):
    check = doc["checks"][0]
    passed, _detail = record.evaluate_check(check)
    return record.problem_line(doc, check, passed, record.unsourced_values(doc, check))


USERS = [3510, 1300, {"unit": 45, "quantity": 50}, 1500]  # 8560 on the user's figures
TAIL = "; if they are your own estimates, the plan fits on the user's figures)"


class OwnAmountsTests(unittest.TestCase):
    def test_a_budget_over_only_with_the_agents_own_lines_says_so(self):
        text = line(document(USERS + [600, 300, 1200]))
        self.assertIn("C1: FAIL within_budget conference budget: total 10660 exceeds total_cap 10500 by 160", text)
        self.assertIn("(also unsourced: amounts 600, amounts 300, amounts 1200)", text)
        self.assertTrue(text.endswith("(fails only with the unsourced amounts 600, 300, 1200: without them total "
                                      "8560 is within total_cap 10500; if they are your own estimates, the plan fits on the user's figures)"), text)

    def test_a_budget_the_users_figures_put_over_gets_no_such_note(self):
        text = line(document(USERS + [600], total_cap=8000, words=WORDS.replace("$10,500", "$8,000")))
        self.assertIn("C1: FAIL", text)
        self.assertNotIn("fails only with", text)

    def test_a_price_per_unit_stays_in_whatever_its_sourcing(self):
        # 300 lunches is the user's 150 people over two days: the agent's arithmetic, not its own line.
        words = "Our budget is $10,500. Lunch is $18 a head for 150 people on both days, coffee $1,300."
        users = [{"unit": 18, "quantity": 300}, 1300]  # 6700
        text = line(document(users + [4000], words=words))
        self.assertIn("amounts quantity 300", text)
        self.assertIn("(fails only with the unsourced amounts 4000: without them total 6700 is within total_cap "
                      "10500; if they are your own estimates, the plan fits on the user's figures)", text)

    def test_an_item_over_the_cap_only_by_the_agents_own_line(self):
        text = line(document(USERS + [4500], item_cap=4000))
        self.assertIn("amount 4500 exceeds item_cap 4000", text)
        self.assertIn("(fails only with the unsourced amounts 4500: without them total 8560 is within total_cap "
                      "10500, and no amount exceeds item_cap 4000; if they are your own estimates, the plan fits on the user's figures)", text)

    def test_no_note_when_the_cap_is_not_the_users_or_nothing_of_theirs_is_left(self):
        self.assertNotIn("fails only with", line(document(USERS + [2500], total_cap=9000)))
        self.assertNotIn("fails only with", line(document([20000], words="Our budget is $10,500.")))

    def test_an_own_line_that_repeats_a_users_figure_reads_as_theirs(self):
        # Values are compared, not meanings: a $1,500 contingency and a $1,500
        # marketing line beside the user's $1,500 travel are sourced, as opus's
        # contingency was on its live record. A limit of the reader.
        text = line(document(USERS + [1500, 1500]))
        self.assertIn("C1: FAIL", text)
        self.assertNotIn("fails only with", text)

    def test_an_amount_only_in_a_replaced_items_words_is_the_users(self):
        # Review of 0.3.36, on test_replaced_sources' launch: "I want to do both
        # marketing options" replaced the items with the $650 and $300 prices, so
        # their words no longer source the check. Those prices are the user's; with
        # a $400 venue the plan is over on the user's figures, and no note may say
        # that it fits at $400.
        budget, options = "The launch budget is $1,200 total. The venue is $400.", (
            "Marketing options: $500 for a local newsletter sponsorship, or $300 for social media ads, or both.")
        rate, both = "The newsletter came back: their sponsorship rate went up to $650, not $500.", (
            "I want to do both marketing options.")
        items = [{"id": "I1", "text": "Budget", "quote": budget, "status": "commitment"},
                 {"id": "I2", "text": "Options", "quote": options, "status": "uncertain"},
                 {"id": "I7", "text": "Rate", "quote": rate, "status": "uncertain"},
                 {"id": "I10", "text": "Both", "quote": both, "status": "commitment", "replaces": ["I2", "I7"]}]
        doc = {"version": 1, "objective": {"text": "Launch", "quote": budget}, "items": items,
               "checks": [{"id": "C3", "kind": "within_budget", "label": "launch", "amounts": [650, 300, 400],
                           "total_cap": 1200, "refs": ["I1", "I2", "I7"]}]}
        text = line(doc)
        self.assertIn("C3: FAIL within_budget launch: total 1350 exceeds total_cap 1200 by 150", text)
        self.assertIn("only in the words of I2 and I7", text)
        self.assertNotIn("fails only with", text)
        # An amount of the agent's own beside them is still named, and only it: the
        # user's 650 and 300 stay in the total.
        doc["checks"][0]["amounts"] = [650, 300, 900]
        self.assertTrue(line(doc).endswith("(fails only with the unsourced amounts 900: without them total 950 is "
                                           "within total_cap 1200; if they are your own estimates, the plan fits on the user's figures)"), line(doc))

    def test_an_amount_worked_out_from_the_users_prices_is_theirs(self):
        # Review of 0.3.36: "Dinner $45 per guest for 20 guests" recorded as a plain
        # 900 is the user's cost, not the agent's line; without it the plan would
        # seem to fit at $400, while the user's costs come to $1,300.
        words = "Budget $1,200. Venue $400. Dinner $45 per guest for 20 guests."
        text = line(document([400, 900], total_cap=1200, words=words))
        self.assertIn("C1: FAIL within_budget conference budget: total 1300 exceeds total_cap 1200 by 100", text)
        self.assertNotIn("fails only with", text)
        # Two counts multiplied are no cost: 10 seats times 50 guests is not a $500 line.
        words = "Budget $1,200. Venue $400. 10 overflow seats; the dinner is for 50 guests."
        self.assertIn("fails only with the unsourced amounts 500", line(document([400, 500, 400], total_cap=1200,
                                                                                  words=words)))
        # A sum or a longer product is not recognised, so the note says what the total
        # is without the amount and leaves to the agent whether it is its own.
        words = "Budget $1,200. Venue $400. Dinner $45 per guest for 10 guests on both days."
        text = line(document([400, 900], total_cap=1200, words=words))
        self.assertTrue(text.endswith("(fails only with the unsourced amounts 900: without them total 400 is within "
                                      "total_cap 1200%s" % TAIL), text)

    def test_the_prompt_and_write_hooks_say_the_same(self):
        # Review of 0.3.43: their CONFLICT line told the agent to "tell the user it is
        # over budget", against the note and the skill.
        words = "Budget $1,200. Venue $400."
        self.assertEqual(record.open_problem_lines(document([400, 900], total_cap=1200, words=words)), [
            "CONFLICT C1: total 1300 exceeds total_cap 1200 by 100 (fails only with the unsourced amounts 900: "
            "without them total 400 is within total_cap 1200%s -> %s" % (TAIL, record.OWN_AMOUNTS_ACTION)])
        self.assertIn("do not call it over budget", record.OWN_AMOUNTS_ACTION)
        # Over on the user's figures, the action is as before.
        theirs = document([400, 900], total_cap=1200, words=words + " Marketing $900.")
        self.assertEqual(record.open_problem_lines(theirs), [
            "CONFLICT C1: total 1300 exceeds total_cap 1200 by 100 -> tell the user it is over budget, or cut only "
            "what they agree to cut"])

    def test_a_reply_that_leads_with_the_users_figures_states_the_problem(self):
        # Review of 0.3.43: the gate read a budget as stated only by its total with the
        # agent's amounts, or its excess, so a reply that did what the skill asks was blocked.
        words = "Budget $1,200. Venue $400."
        doc = document([400, 900], total_cap=1200, words=words)
        for reply in ("Your figures total $400, within your $1,200 budget. My optional marketing estimate would "
                      "add $900.",
                      "Your figures total $400, within your $1,200 budget.\nMy marketing estimate would add $900."):
            self.assertEqual(record.stated_checks(doc, reply), {"C1"}, reply)
        # The agent's amount must still be named as its own.
        self.assertEqual(record.stated_checks(doc, "Your figures total $400, within your $1,200 budget."), set())
        # The total with the agent's amounts still states it.
        self.assertEqual(record.stated_checks(doc, "With my $900 marketing estimate the plan is $1,300, over your "
                                                   "$1,200 budget."), {"C1"})
        # Over on the user's figures, their part of the total within the cap says nothing.
        theirs = document([400, 900], total_cap=1200, words=words + " Marketing $900.")
        self.assertEqual(record.stated_checks(theirs, "The venue is $400, within your $1,200 budget. Marketing "
                                                      "would add $900, my estimate."), set())
        # With an item cap, the line states both failures.
        doc = document(USERS + [4500], item_cap=4000)
        self.assertEqual(record.stated_checks(doc, "On your figures the plan comes to $8,560, within your $10,500 "
                                                   "budget, and no line is over $4,000.\nMy signage estimate would "
                                                   "add $4,500."), {"C1"})

    def test_failing_only_on_own_lines_is_a_problem_apart(self):
        own = line(document(USERS + [600, 300, 1200]))
        theirs = line(document(USERS + [600], total_cap=8000, words=WORDS.replace("$10,500", "$8,000")))
        self.assertEqual(record._problem_key(own), "C1 FAIL own")
        self.assertEqual(record._problem_key(theirs), "C1 FAIL")


class OwnAmountsGateTests(unittest.TestCase):
    """After the session's three blocks, a budget that comes to fail only with the
    agent's own lines gets a block of its own, so the agent learns the plan fits."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(os.path.join(project, ".rumbo"))
        self.record = os.path.join(project, ".rumbo", "record.json")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(self.transcript, "w", encoding="utf-8") as handle:
            for text in (OBJECTIVE, WORDS):
                handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, doc):
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)

    def stop(self, reply="Here is the budget."):
        payload = {"session_id": "s1", "transcript_path": self.transcript, "stop_hook_active": False,
                   "last_assistant_message": reply}
        proc = subprocess.run([sys.executable, SCRIPT, "stop-gate", "--record", self.record],
                              input=json.dumps(payload), text=True, capture_output=True, env=self.env, timeout=10)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        return json.loads(proc.stdout)["reason"] if proc.stdout.strip() else None

    def run_hook(self, command, payload):
        proc = subprocess.run([sys.executable, SCRIPT, command, "--record", self.record], input=json.dumps(payload),
                              text=True, capture_output=True, env=self.env, timeout=10)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        return proc.stdout

    def test_the_prompt_and_write_hooks_show_the_note_and_its_action(self):
        self.write(document(USERS + [600, 300, 1200]))
        note = ("(fails only with the unsourced amounts 600, 300, 1200: without them total 8560 is within "
                "total_cap 10500; if they are your own estimates, the plan fits on the user's figures) -> "
                + record.OWN_AMOUNTS_ACTION)
        shown = self.run_hook("show", {"prompt": "What does the budget look like?", "session_id": "s1"})
        self.assertIn("CONFLICT C1: total 10660 exceeds total_cap 10500 by 160 (45 x 50 = 2250) " + note, shown)
        held = json.loads(self.run_hook("pre-write", {
            "session_id": "s1", "cwd": os.path.dirname(os.path.dirname(self.record)), "tool_name": "Write",
            "tool_input": {"file_path": os.path.join(os.path.dirname(os.path.dirname(self.record)), "budget.md")}}))
        reason = held["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn(note, reason)
        self.assertNotIn("tell the user it is over budget", shown + reason)

    def test_a_reply_that_leads_with_the_users_figures_passes(self):
        self.write(document(USERS + [600, 300, 1200]))
        self.assertIsNone(self.stop("On your figures the plan comes to $8,560, within your $10,500 budget.\n"
                                    "My own estimates would add marketing $600, insurance $300 and a $1,200 "
                                    "contingency."))
        # 0.3.53: told in full and unchanged, so a later reply need not say it again.
        self.assertIsNone(self.stop())

    def test_the_change_to_failing_only_on_own_lines_gets_its_own_block(self):
        # Over on the user's figures too: lunch counted twice.
        self.write(document(USERS + [3510, 1200]))
        reasons = [self.stop() for _ in range(4)]
        self.assertTrue(all(reasons[:3]), reasons)
        self.assertNotIn("fails only with", reasons[0])
        self.assertIsNone(reasons[3])
        # The duplicate lunch is dropped; only the agent's own 1,200 and 1,000 keep it over.
        self.write(document(USERS + [1200, 1000]))
        reason = self.stop()
        self.assertIn("(fails only with the unsourced amounts 1200, 1000: without them total 8560 is within "
                      "total_cap 10500; if they are your own estimates, the plan fits on the user's figures)", reason)


if __name__ == "__main__":
    unittest.main()
