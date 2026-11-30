"""A new problem still gets a block after the session's three (0.3.33).

The Stop gate blocks at most three times per session while problems remain,
and its count resets only once every problem is gone. In a long live run
(eval case 14) the three blocks were spent within 7 turns on haiku, 11 on opus
and 49 on sonnet, on assumed values that stayed open; every later stop passed,
including stops with a conflict no block had named, such as a budget pushed
over its cap by the agent's own estimates. Now, once the three are spent, a
problem that no block in the session has named gets one block, at a stop the
agent reached on its own, naming only the new problems.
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

OBJECTIVE = "Please help me plan the conference on March 12."
PRINTER = "The printer needs the names by March 20."
CATERING = "The caterer quoted $650 and our budget is $600."
DEADLINE = {"id": "C1", "kind": "before", "label": "printer deadline", "first": "03-20", "second": "03-12",
            "refs": ["I1"]}


def budget(amount):
    return {"id": "C2", "kind": "within_budget", "label": "catering", "amounts": [amount], "total_cap": 600,
            "refs": ["I2"]}


class LateBlockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(os.path.join(project, ".rumbo"))
        self.record = os.path.join(project, ".rumbo", "record.json")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(self.transcript, "w", encoding="utf-8") as handle:
            for text in (OBJECTIVE, PRINTER, CATERING):
                handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")
        self.checks([DEADLINE])

    def tearDown(self):
        self.tmp.cleanup()

    def checks(self, checks):
        document = {"version": 1, "objective": {"text": "Conference", "quote": OBJECTIVE},
                    "items": [{"id": "I1", "text": "Printer deadline", "quote": PRINTER, "status": "commitment"},
                              {"id": "I2", "text": "Catering", "quote": CATERING, "status": "commitment"}],
                    "checks": checks}
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(document, handle)

    def stop(self, reply="Here is the plan.", chained=False):
        payload = {"session_id": "s1", "transcript_path": self.transcript, "stop_hook_active": chained,
                   "last_assistant_message": reply}
        proc = subprocess.run([sys.executable, SCRIPT, "stop-gate", "--record", self.record],
                              input=json.dumps(payload), text=True, capture_output=True, env=self.env, timeout=10)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        return json.loads(proc.stdout)["reason"] if proc.stdout.strip() else None

    def spend_the_blocks(self):
        reasons = [self.stop() for _ in range(4)]
        self.assertTrue(all(reasons[:3]), reasons)
        self.assertIsNone(reasons[3], "the same open problem still has only three blocks")

    def test_a_problem_no_block_named_gets_one_block_after_the_three(self):
        self.spend_the_blocks()
        self.checks([DEADLINE, budget(650)])
        reason = self.stop()
        self.assertIn("C2: FAIL within_budget catering: total 650 exceeds total_cap 600 by 50", reason)
        self.assertNotIn("C1", reason, "only the new problem is named")
        self.assertIn("Before finishing, resolve each conflict", reason)
        self.assertIsNone(self.stop(), "once named, it has had its block")

    def test_never_right_after_a_block(self):
        self.spend_the_blocks()
        self.checks([DEADLINE, budget(650)])
        self.assertIsNone(self.stop(chained=True))
        self.assertIn("C2: FAIL", self.stop())

    def test_a_problem_that_goes_away_and_comes_back_is_new_again(self):
        self.spend_the_blocks()
        self.checks([DEADLINE, budget(650)])
        self.assertIn("C2: FAIL", self.stop())
        # Settled with the user's own figure, so the problem is gone (a made-up
        # 550 would be a new, unsourced problem and get its own block).
        self.checks([DEADLINE, budget(600)])
        self.assertIsNone(self.stop())
        self.checks([DEADLINE, budget(650)])
        self.assertIn("C2: FAIL", self.stop())

    def test_a_problem_settled_while_the_reply_states_the_rest_is_new_again(self):
        # Review of 0.3.33: a stop whose reply states every remaining problem
        # passes without a block, and the named set must still drop what was settled.
        self.checks([DEADLINE, budget(650)])
        self.spend_the_blocks()
        self.checks([DEADLINE, budget(600)])
        self.assertIsNone(self.stop("The printer needs the names by March 20, but the conference is March 12."))
        self.checks([DEADLINE, budget(650)])
        reason = self.stop()
        self.assertIn("C2: FAIL", reason)
        self.assertNotIn("C1", reason)

    def test_a_new_problem_the_reply_states_needs_no_block(self):
        self.spend_the_blocks()
        self.checks([DEADLINE, budget(650)])
        self.assertIsNone(self.stop("Catering at $650 is over the $600 budget."))

    def test_the_count_still_resets_when_every_problem_is_gone(self):
        self.spend_the_blocks()
        # Settled (removing a failing check would itself be reported).
        self.checks([dict(DEADLINE, first="03-12", second="03-20")])
        self.assertIsNone(self.stop())
        self.checks([DEADLINE])
        reasons = [self.stop() for _ in range(4)]
        self.assertTrue(all(reasons[:3]), reasons)
        self.assertIsNone(reasons[3])

    def test_a_problem_is_known_by_what_it_is_about_and_what_is_wrong(self):
        self.assertEqual(record._problem_key("C21: UNSOURCED fits_window day two: segments_min 90 not in the "
                                             "user's quoted words"), "C21 UNSOURCED")
        self.assertEqual(record._problem_key("C3: FAIL within_budget budget: total 11308 exceeds total_cap 10500 "
                                             "by 808"), "C3 FAIL")
        self.assertEqual(record._problem_key("OUTCOME O2: STALE_EVIDENCE: budget.md stale -> owner you; next"),
                         "OUTCOME O2 STALE_EVIDENCE")
        self.assertEqual(record._problem_key("items[9].quote: UNVERIFIED: quote not found in the user's messages"),
                         "items[9].quote UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
