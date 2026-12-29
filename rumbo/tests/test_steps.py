"""A plan in steps is kept, and a step the user takes out stays out."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

import capture  # noqa: E402
import record as R  # noqa: E402
import steps  # noqa: E402

with open(os.path.join(HERE, "fixtures", "steps.json"), encoding="utf-8") as _handle:
    CASES = json.load(_handle)
PLAN = ("We're building a trail tool. The steps: first trails.py, which reads a CSV. Then stats.py. Then search.py, which "
        "finds a trail. Last a README. No tests for now. Do the first one.")
EMPTY = {"version": 1, "objective": {"text": "", "quote": ""}, "items": [], "checks": []}


def found(message):
    return steps.plan(capture.typed_rows(message, R), R._typed_text(message))


class PlanTests(unittest.TestCase):
    def test_plans_are_read_in_the_users_words(self):
        for message in CASES["plans"]:
            with self.subTest(message=message[:60]):
                plan = found(message)
                self.assertIsNotNone(plan)
                self.assertGreaterEqual(plan[1], 3)
                self.assertTrue(R._quote_in(R._fold(plan[0]), R._fold(message)))

    def test_other_messages_are_not_plans(self):
        for message in CASES["others"]:
            with self.subTest(message=message[:60]):
                self.assertIsNone(found(message))

    def test_one_proposal_for_the_plan_and_one_for_the_limit(self):
        rows = capture.candidates(PLAN, EMPTY, R)
        self.assertEqual([(row["kind"], row.get("steps")) for row in rows], [("steps", 4), ("reject", None)])
        held = dict(EMPTY, items=[{"id": "I1", "status": "commitment", "text": "Plan", "quote": rows[0]["quote"]}])
        self.assertEqual([row["kind"] for row in capture.candidates(PLAN, held, R)], ["reject"])


class TakenBackTests(unittest.TestCase):
    def notes(self, plan, later, status="rejected"):
        record = json.loads(json.dumps(EMPTY))
        if plan.startswith("OBJECTIVE "):
            record["objective"]["text"] = plan[len("OBJECTIVE "):]
        else:
            record["items"].append({"id": "I1", "status": "commitment", "text": "The plan", "quote": plan})
        record["items"].append({"id": "I2", "status": status, "text": "x", "quote": later})
        return R._steps_taken_back(record)

    def test_only_the_step_that_is_named_goes(self):
        for plan, later, goes in CASES["taken_back"]:
            with self.subTest(later=later):
                self.assertEqual(bool(self.notes(plan, later)[0]), bool(goes))

    def test_a_no_inside_the_plan_itself_takes_nothing_out(self):
        plan = "First port the models. Don't touch the views yet. Then port the views. Then delete the old app."
        self.assertEqual(self.notes(plan, "Don't touch the views yet."), ({}, None))


class HookTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = root.name
        self.record = os.path.join(self.root, "record.json")

    def run_record(self, command, *args, stdin=""):
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "record.py"), command, "--record", self.record, *args],
                              input=stdin, text=True, capture_output=True, cwd=self.root,
                              env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.root, "state"), RUMBO_LOG="0"))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def show(self, prompt, session="s1"):
        return self.run_record("show", stdin=json.dumps({"session_id": session, "prompt": prompt}))

    def test_a_plan_suggests_a_record_also_next_to_a_planning_word(self):
        self.assertIn("lays the work out in 4 steps", self.show(PLAN))
        self.assertIn("lays the work out in 3 steps", self.show("Plan:\n1. outline\n2. draft\n3. index\n\nDo 1.", "s2"))

    def test_the_next_session_is_told_which_step_is_out(self):
        self.run_record("init", "--objective", "Trail tool", "--quote", "-", stdin="We're building a trail tool.\n")
        self.show(PLAN)
        self.run_record("add", "--from", "P1", "--text", "Four steps")
        self.assertNotIn("leave out of the plan", self.show("Carry on.", "s2"))
        self.show("And skip the search, nobody asked for it.")
        with open(os.path.join(self.root, "pending.json"), encoding="utf-8") as handle:
            last = json.load(handle)["proposals"][-1]["id"]
        self.run_record("add", "--from", last, "--text", "No search")
        out = self.show("Finish the rest of the plan.", "s3")
        self.assertIn('Four steps (WITHOUT the step "search.py": see I2)', out)
        self.assertIn('rumbo: leave out of the plan: "search.py" (I2, the user: "And skip the search, nobody asked for it.")', out)
        self.assertNotIn("leave out of the plan", self.show("Why is the sky blue?", "s3"))
        self.assertIn("leave out of the plan", self.show("Now do the next one.", "s3"))
        brief = json.loads(self.run_record("brief", stdin="{}"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn('(WITHOUT the step "search.py": see I2)', brief)


if __name__ == "__main__":
    unittest.main()
