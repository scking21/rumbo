"""A handoff says what it did not measure, how close a pass was, and when a date has two readings.

Each case is a live run on 0.3.68 that handed off COMPLETE without a word:
an outcome verified on the agent's word alone, $60 and $39.50 under a $100
cap, and "4/3" read as March 4 when April 3 fails the deadline.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"


class HandoffGapTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / ".rumbo" / "record.json"
        self.path.parent.mkdir()

    def write(self, quote, outcomes, checks=()):
        doc = dict(version=1, objective=dict(text="Plan", quote=quote), target="Plan",
                   outcomes=list(outcomes), checks=list(checks), items=[])
        self.path.write_text(json.dumps(doc))

    def run_record(self, command, *options):
        result = subprocess.run([sys.executable, "-I", "-S", SCRIPT, command, "--record", self.path,
                                 *(["--root", self.root] if command == "handoff" else []), *options],
                                text=True, capture_output=True, timeout=20)
        return result.returncode, json.loads(result.stdout)

    @staticmethod
    def outcome(**extra):
        row = dict(id="plan", text="Plan", owner="agent", status="verified",
                   acceptance="It fits", evidence="Checked")
        row.update(extra)
        return row

    # Unmeasured outcomes

    def test_outcome_verified_on_the_agents_word_is_named_beside_complete(self):
        self.write("Write the guide.", [self.outcome(evidence="I wrote it")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))
        self.assertEqual(report["unmeasured_outcomes"], ["plan"])
        self.assertIn("agent's word", report["unmeasured_note"])
        self.assertTrue(report["outcomes"][0]["unmeasured"])

    def test_a_bound_check_makes_an_outcome_measured(self):
        self.write("Lines $20 and $30, limit $100.", [self.outcome(required_checks=["price"])],
                   [dict(id="price", kind="within_budget", amounts=[20, 30], total_cap=100)])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))
        self.assertNotIn("unmeasured_outcomes", report)
        self.assertNotIn("unmeasured", report["outcomes"][0])
        self.assertNotIn("thin_margins", report)

    def test_open_outcomes_are_not_called_unmeasured(self):
        self.write("Write the guide.", [self.outcome(status="runnable", next_action="Write it")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (1, "CONTINUE"))
        self.assertNotIn("unmeasured_outcomes", report)

    # Thin margins

    def test_a_budget_that_passes_by_fifty_cents_is_flagged_not_failed(self):
        self.write("Parts cost $60 and $39.50, and the limit is $100.",
                   [self.outcome(required_checks=["price"])],
                   [dict(id="price", kind="within_budget", amounts=[60, 39.5], total_cap=100)])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))
        check, = report["outcomes"][0]["required_checks"]
        self.assertEqual((check["state"], check["margin"], check["margin_unit"]), ("passed", "0.5", "money"))
        self.assertTrue(check["thin_margin"])
        detail, = report["thin_margins"]
        self.assertIn("0.5 under total_cap", detail)
        code, explained = self.run_record("explain")
        row, = explained["checks"]
        self.assertEqual((code, row["status"], row["thin_margin"]), (0, "PASS", True))

    def test_a_wide_budget_margin_is_reported_without_a_flag(self):
        self.write("Parts cost $60 and $30, and the limit is $100.",
                   [self.outcome(required_checks=["price"])],
                   [dict(id="price", kind="within_budget", amounts=[60, 30], total_cap=100)])
        _, report = self.run_record("handoff")
        check, = report["outcomes"][0]["required_checks"]
        self.assertEqual(check["margin"], "10")
        self.assertNotIn("thin_margin", check)

    def test_a_window_with_minutes_to_spare_is_flagged(self):
        self.write("Start at 09:00, two talks of 60 and 57 minutes, out by 11:00.",
                   [self.outcome(required_checks=["day"])],
                   [dict(id="day", kind="fits_window", start="09:00", end="11:00", segments_min=[60, 57])])
        code, report = self.run_record("handoff")
        check, = report["outcomes"][0]["required_checks"]
        self.assertEqual((code, check["margin"], check["margin_unit"]), (0, 3, "minutes"))
        self.assertIn("3 min before the window closes", report["thin_margins"][0])

    # Two date readings

    def test_a_date_with_two_readings_holds_the_handoff_when_the_other_reading_fails(self):
        self.write("The parts arrive 4/3 and the deadline is 3/12.",
                   [self.outcome(required_checks=["due"])],
                   [dict(id="due", kind="before", first="03-04", second="12-03")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (1, "CONTINUE"))
        row, = report["outcomes"]
        self.assertEqual(row["effective_status"], "runnable")
        self.assertIn("which reading of the quoted dates", row["next_action"])
        self.assertNotIn("review-roles", row["next_action"])
        check, = row["required_checks"]
        self.assertEqual(check["state"], "review")
        self.assertIn("04-03 and 03-12", check["detail"])
        self.assertEqual([(r["first"], r["second"], r["passed"]) for r in check["date_readings"]][0],
                         ("03-04", "12-03", True))
        code, explained = self.run_record("explain")
        row, = explained["checks"]
        self.assertEqual((code, row["status"]), (1, "REVIEW"))
        self.assertEqual(len(row["date_readings"]), 4)

    def test_written_months_have_one_reading(self):
        self.write("The parts arrive March 4 and the deadline is December 3.",
                   [self.outcome(required_checks=["due"])],
                   [dict(id="due", kind="before", first="03-04", second="12-03")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))
        self.assertNotIn("date_readings", report["outcomes"][0]["required_checks"][0])

    def test_two_readings_that_agree_change_nothing(self):
        self.write("The parts arrive 1/2 and the deadline is 11/12.",
                   [self.outcome(required_checks=["due"])],
                   [dict(id="due", kind="before", first="01-02", second="11-12")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))

    def test_a_day_above_twelve_has_one_reading(self):
        self.write("The parts arrive 4/3 and the deadline is 12/25.",
                   [self.outcome(required_checks=["due"])],
                   [dict(id="due", kind="before", first="04-03", second="12-25")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))

    def test_one_quoted_date_at_both_ends_is_read_one_way(self):
        self.write("The parts arrive 4/3 and are due on the same date, 4/3.",
                   [self.outcome(required_checks=["due"])],
                   [dict(id="due", kind="before", first="04-03", second="04-03")])
        code, report = self.run_record("handoff")
        self.assertEqual((code, report["status"]), (0, "COMPLETE"))
        self.assertNotIn("date_readings", report["outcomes"][0]["required_checks"][0])


if __name__ == "__main__":
    unittest.main()
