"""finishes_by: a multi-task schedule check computed by the engine's own forecast (0.3.71).

The ladder is modelled on eval case 17 (the chain adds a 1-day permit, templating and counters tasks): a kitchen chain started on 2027-10-11 that must finish
before 2027-11-20. Every finish below is what schedule.forecast returns for the
recorded tasks; record.py does no date arithmetic of its own for this kind.
"""
import copy
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")
HOOK = os.path.join(os.path.dirname(SCRIPT), "hook.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402

OBJECTIVE = "Please help me plan the kitchen remodel."
CHAIN = [("permit", 1, None), ("demo", 3, "permit"), ("subfloor", 2, "demo"), ("rough", 5, "subfloor"),
         ("cab", 2, "rough"), ("templ", 1, "cab"), ("fab", 10, "templ"), ("counter", 1, "fab"),
         ("back", 2, "counter"), ("floor", 3, "counter")]


def quote(fab=10, cab="October 22, 2027", days_off=""):
    return ("The kitchen has to be done before November 20, 2027, and Delgado starts October 11, 2027. "
            "Permit 1 day, demo 3 days, subfloor 2 days, rough-in 5 days, cabinets 2 days but they cannot "
            "arrive before %s, templating 1 day, fabrication %d days, counters 1 day, backsplash 2 days, "
            "floor 3 days.%s" % (cab, fab, days_off))


def kitchen(fab=10, cab="2027-10-22", days_off=None, rule="before"):
    tasks = []
    for name, days, after in CHAIN:
        task = {"id": name, "workdays": fab if name == "fab" else days}
        if after:
            task["after"] = [after]
        if name == "cab":
            task["not_before"] = cab
        tasks.append(task)
    check = {"id": "C1", "kind": "finishes_by", "label": "kitchen finish", "start": "2027-10-11",
             "due": "2027-11-20", "rule": rule, "tasks": tasks, "refs": ["I1"]}
    if days_off:
        check["days_off"] = days_off
    return check


def document(check, text=None):
    return {"version": 1, "objective": {"text": "Kitchen", "quote": OBJECTIVE},
            "items": [{"id": "I1", "text": "The schedule", "quote": text or quote(), "status": "commitment"}],
            "checks": [check]}


def budget_document(total):
    text = "The caterer quoted $%d and our budget is $600." % total
    return {"version": 1, "objective": {"text": "Party", "quote": OBJECTIVE},
            "items": [{"id": "I1", "text": "Catering", "quote": text, "status": "commitment"}],
            "checks": [{"id": "C1", "kind": "within_budget", "label": "catering", "amounts": [total],
                        "total_cap": 600, "refs": ["I1"]}]}


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(self.tmp.name, "project")
        os.makedirs(os.path.join(self.project, ".rumbo"))
        self.path = os.path.join(self.project, ".rumbo", "record.json")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.tmp.name, "state"))

    def write(self, doc):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(self.transcript, "w", encoding="utf-8") as handle:
            for text in [doc["objective"]["quote"]] + [item["quote"] for item in doc["items"]]:
                handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")

    def run_record(self, *args, script=SCRIPT, payload=""):
        return subprocess.run([sys.executable, script, *args], input=payload, text=True,
                              capture_output=True, env=self.env, timeout=20)

    def digest(self):
        with open(self.path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()


class LadderTests(unittest.TestCase):
    def forecast(self, **options):
        return record.schedule_forecast(kitchen(**options))

    def test_ten_day_fabrication_finishes_two_workdays_early(self):
        check = kitchen()
        self.assertEqual(record.evaluate_check(check)[0], True)
        plan = record.schedule_forecast(check)
        self.assertEqual((plan["finish"], plan["margin_workdays"]), ("2027-11-17", 2))

    def test_fifteen_day_fabrication_finishes_three_workdays_late(self):
        passed, detail = record.evaluate_check(kitchen(fab=15))
        self.assertFalse(passed)
        self.assertEqual(self.forecast(fab=15)["finish"], "2027-11-24")
        self.assertIn("finishes 2027-11-24, 3 workdays late for 2027-11-20 (must finish before it)", detail)

    def test_cabinets_arriving_three_days_early_change_nothing(self):
        plan = self.forecast(fab=15, cab="2027-10-19")
        self.assertEqual((plan["finish"], plan["margin_workdays"]), ("2027-11-24", -3))

    def test_a_day_off_pushes_the_finish_one_workday_each(self):
        veterans = self.forecast(fab=15, days_off=["2027-11-11"])
        self.assertEqual((veterans["finish"], veterans["margin_workdays"]), ("2027-11-25", -4))
        both = self.forecast(fab=15, days_off=["2027-11-11", "2027-11-25"])
        self.assertEqual((both["finish"], both["margin_workdays"]), ("2027-11-26", -4))

    def test_by_allows_the_due_day_that_before_forbids(self):
        wednesday = dict(kitchen(), due="2027-11-17")
        self.assertEqual(record.schedule_forecast(dict(wednesday, rule="by"))["margin_workdays"], 0)
        self.assertEqual(record.schedule_forecast(dict(wednesday, rule="before"))["margin_workdays"], -1)

    def test_a_by_finish_on_the_due_day_is_not_called_before_it(self):
        detail = record.evaluate_check(dict(kitchen(), due="2027-11-17", rule="by"))[1]
        self.assertIn("0 workdays to spare by 2027-11-17", detail)

    def test_the_critical_path_is_listed_in_the_order_the_tasks_start(self):
        plan = self.forecast()
        self.assertEqual(plan["critical"], ["permit", "demo", "subfloor", "rough", "cab", "templ", "fab",
                                            "counter", "floor"])
        self.assertNotEqual(plan["critical"], sorted(plan["critical"]))
        self.assertEqual((plan["slack"]["back"], plan["slack"]["floor"]), (1, 0))

    def test_the_finish_comes_from_the_engine(self):
        engine = record._schedule_engine()
        canned = {"finish": "2031-01-02", "critical_ids": ["permit"], "deadline_margin_workdays": -9,
                  "tasks": [{"id": "permit", "start": "2031-01-02", "finish": "2031-01-02", "slack_workdays": 0}]}
        record._FORECASTS.clear()
        self.addCleanup(record._FORECASTS.clear)
        with mock.patch.object(engine, "forecast", return_value=canned):
            passed, detail = record.evaluate_check(kitchen())
        self.assertFalse(passed)
        self.assertIn("finishes 2031-01-02, 9 workdays late", detail)

    def test_a_margin_of_one_workday_is_thin(self):
        thin = dict(kitchen(), due="2027-11-19")
        self.assertEqual(record.check_margin(thin), (1, "workdays", True))
        self.assertEqual(record.check_margin(kitchen()), (2, "workdays", False))
        self.assertIsNone(record.check_margin(kitchen(fab=15)))


class ValidationTests(Project):
    def faults(self, mutate):
        check = kitchen()
        mutate(check)
        return record.validate_record(document(check))

    def test_an_unknown_after_id_is_a_bad_value(self):
        faults = self.faults(lambda c: c["tasks"][1].update(after=["permitt"]))
        self.assertEqual(len(faults), 1)
        self.assertIn("checks[0].tasks[1].after: CHECK_BAD_VALUE: permitt is not a task id", faults[0])

    def test_a_cycle_is_a_fault_not_a_traceback(self):
        check = kitchen()
        check["tasks"][0]["after"] = ["floor"]
        self.write(document(check))
        result = self.run_record("validate", "--record", self.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("CHECK_BAD_VALUE: tasks wait on each other in a cycle", result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        # A hook reads a hand-edited record with the cycle in it without crashing too.
        self.assertEqual(self.run_record("show", "--record", self.path).returncode, 0)

    def test_a_task_that_waits_on_itself_is_a_cycle(self):
        faults = self.faults(lambda c: c["tasks"][0].update(after=["permit"]))
        self.assertIn("cycle: permit", faults[0])

    def test_durations_are_positive_whole_numbers(self):
        for bad in (0, -2, 2.5, "3", True):
            faults = self.faults(lambda c: c["tasks"][1].update(workdays=bad))
            self.assertIn("tasks[1].workdays: CHECK_BAD_VALUE", faults[0], bad)

    def test_task_ids_are_unique(self):
        faults = self.faults(lambda c: c["tasks"][1].update(id="permit"))
        self.assertTrue(any("use an id that no other task uses: permit" in fault for fault in faults))

    def test_dates_must_be_full_dates(self):
        for field in ("start", "due"):
            for bad in ("10-11", "2027-02-30", "Oct 11"):
                faults = self.faults(lambda c: c.update({field: bad}))
                self.assertIn("checks[0].%s: CHECK_BAD_VALUE: use a full date" % field, faults[0], bad)
        faults = self.faults(lambda c: c["tasks"][4].update(not_before="10-22"))
        self.assertIn("tasks[4].not_before: CHECK_BAD_VALUE", faults[0])
        faults = self.faults(lambda c: c.update(days_off=["11-11"]))
        self.assertIn("days_off[0]: CHECK_BAD_VALUE", faults[0])

    def test_the_rule_must_be_said(self):
        self.assertIn("rule: RECORD_MISSING_FIELD", self.faults(lambda c: c.pop("rule"))[0])
        self.assertIn('rule: CHECK_BAD_VALUE: use "before" or "by"', self.faults(lambda c: c.update(rule="on"))[0])

    def test_a_valid_check_has_no_faults(self):
        self.assertEqual(record.validate_record(document(kitchen(days_off=["2027-11-11"]))), [])


class SourcingTests(Project):
    def unsourced(self, check, text=None):
        doc = document(check, text)
        self.assertEqual(record.validate_record(doc), [])
        return record.unsourced_values(doc, check)

    def test_every_number_and_date_the_user_said_is_sourced(self):
        self.assertEqual(self.unsourced(kitchen()), [])
        late = quote(fab=15, cab="October 19, 2027", days_off=" Closed November 11, 2027.")
        self.assertEqual(self.unsourced(kitchen(fab=15, cab="2027-10-19", days_off=["2027-11-11"]), late), [])

    def test_a_duration_the_user_never_said_names_its_task(self):
        labels = self.unsourced(kitchen(fab=8))
        self.assertEqual(labels, ["fab workdays 8"])
        self.write(document(kitchen(fab=8)))
        result = self.run_record("check", "--record", self.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("C1: UNSOURCED finishes_by kitchen finish: fab workdays 8 not in the user's quoted words",
                      result.stdout)

    def test_a_date_the_agent_worked_out_names_its_task(self):
        labels = self.unsourced(kitchen(cab="2027-10-24"))
        self.assertEqual(labels, ["cab not_before month-day 2027-10-24"])

    def test_a_year_the_user_never_said_is_unsourced(self):
        labels = self.unsourced(kitchen(), quote().replace("2027", "this year"))
        self.assertIn("start year 2027", labels)
        self.assertIn("due year 2027", labels)


class ConflictReadingTests(unittest.TestCase):
    def stated(self, reply, fab=15):
        doc = document(kitchen(fab=fab), quote(fab=fab))
        return record.stated_checks(doc, reply)

    def test_a_reply_naming_the_slipped_finish_and_the_due_date_states_it(self):
        reply = "Fabrication at 15 days finishes the job on November 24, 2027, past your November 20, 2027 date."
        self.assertEqual(self.stated(reply), {"C1"})

    def test_a_reply_that_names_only_one_date_does_not(self):
        self.assertEqual(self.stated("The job should be done by November 20, 2027."), set())
        self.assertEqual(self.stated("We are on track."), set())

    def test_a_passing_check_needs_no_statement(self):
        self.assertEqual(record.open_problem_lines(document(kitchen())), [])


class HookTests(Project):
    def pre_write(self):
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": self.project,
                   "tool_input": {"file_path": os.path.join(self.project, "plan.md"), "content": "x"}}
        result = self.run_record("pre-write", "--record", self.path, payload=json.dumps(payload))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout)["hookSpecificOutput"] if result.stdout.strip() else None

    def stop(self, reply="Here is the plan."):
        payload = {"session_id": "s1", "transcript_path": self.transcript, "stop_hook_active": False,
                   "last_assistant_message": reply}
        result = self.run_record("stop-gate", "--record", self.path, payload=json.dumps(payload))
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_a_failing_schedule_holds_a_write_and_blocks_a_stop_like_a_budget(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        held, blocked = self.pre_write(), self.stop()
        self.write(budget_document(650))
        budget_held, budget_blocked = self.pre_write(), self.stop()

        self.assertEqual(held.keys(), budget_held.keys())
        shown = held.get("permissionDecisionReason") or held["additionalContext"]
        self.assertIn("CONFLICT C1: finishes 2027-11-24, 3 workdays late for 2027-11-20", shown)
        self.assertIn("shorten only what they agree to", shown)
        self.assertEqual(blocked["decision"], budget_blocked["decision"])
        self.assertEqual(blocked["decision"], "block")
        self.assertIn("C1: FAIL finishes_by kitchen finish: finishes 2027-11-24", blocked["reason"])
        self.assertIn("Before finishing, resolve each conflict", blocked["reason"])

    def test_the_schedule_passing_holds_and_blocks_nothing(self):
        self.write(document(kitchen()))
        self.assertIsNone(self.pre_write())
        self.assertIsNone(self.stop())

    def test_a_stop_that_states_the_slip_is_not_blocked(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        reply = "Fabrication at 15 days finishes the job on November 24, 2027, past your November 20, 2027 date."
        self.assertIsNone(self.stop(reply))

    def test_a_reply_that_names_both_dates_but_says_on_time_does_not_state_the_conflict(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        reply = "Good news: we finish November 24, 2027, so we are on track for November 20, 2027."
        self.assertEqual(self.stop(reply)["decision"], "block")

    def test_a_before_check_can_become_a_finishes_by_check(self):
        old = {"id": "C1", "kind": "before", "label": "dates", "first": "2027-10-11", "second": "2027-11-20",
               "refs": ["I1"]}
        new = dict(kitchen(fab=15), id="C2", replaces=["C1"])
        doc = document(old, quote(fab=15))
        doc["checks"].append(new)
        self.write(doc)
        self.assertEqual(record.validate_record(doc), [])
        self.assertEqual(record.replaced_checks(doc), {"C1"})
        doc["checks"][1]["kind"] = "within_budget"
        self.assertTrue(any("same kind" in fault for fault in record.validate_record(doc)))

    def test_show_lists_the_conflict_with_its_action(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        shown = self.run_record("show", "--record", self.path).stdout
        self.assertIn("CONFLICT C1: finishes 2027-11-24", shown)
        self.assertIn("name the tasks on the critical path", shown)

    def test_check_and_explain_report_the_row(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        result = self.run_record("check", "--record", self.path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("C1: FAIL finishes_by kitchen finish: finishes 2027-11-24", result.stdout)
        row = json.loads(self.run_record("explain", "--record", self.path).stdout)["checks"][0]
        self.assertEqual((row["status"], row["finish"], row["margin_workdays"]), ("FAIL", "2027-11-24", -3))
        self.assertEqual(row["critical"][0], "permit")
        self.assertEqual(row["slack"]["back"], 1)

    def test_handoff_reports_the_margin_of_a_required_check(self):
        doc = document(kitchen())
        doc.update(target="Kitchen", outcomes=[{"id": "plan", "text": "Plan", "owner": "agent", "status": "verified",
                                                "acceptance": "Finishes in time", "evidence": "Checked",
                                                "required_checks": ["C1"]}])
        self.write(doc)
        result = self.run_record("handoff", "--record", self.path, "--root", self.project)
        report = json.loads(result.stdout)
        check, = report["outcomes"][0]["required_checks"]
        self.assertEqual((check["state"], check["margin"], check["margin_unit"]), ("passed", 2, "workdays"))


class DateReviewTests(Project):
    def doc(self, due="2027-03-04"):
        check = {"id": "C1", "kind": "finishes_by", "label": "job", "start": "2027-03-01", "due": due,
                 "rule": "before", "tasks": [{"id": "work", "workdays": 5}], "refs": ["I1"]}
        text = "We start March 1, 2027 and it must be done before 04/03/2027. The work is 5 days."
        return document(check, text)

    def test_an_ambiguous_quoted_due_date_holds_a_pass_for_review(self):
        doc = self.doc(due="2027-04-03")
        doc.update(target="Job", outcomes=[{"id": "plan", "text": "Plan", "owner": "agent", "status": "verified",
                                            "acceptance": "Done in time", "evidence": "Checked",
                                            "required_checks": ["C1"]}])
        self.write(doc)
        self.assertTrue(record.evaluate_check(doc["checks"][0])[0])
        readings = record.date_readings(doc, doc["checks"][0])
        self.assertEqual([row["passed"] for row in readings], [True, False])
        result = self.run_record("handoff", "--record", self.path, "--root", self.project)
        check, = json.loads(result.stdout)["outcomes"][0]["required_checks"]
        self.assertEqual((check["state"], check["date_review"]), ("review", True))

    def test_an_unambiguous_date_is_not_reviewed(self):
        doc = self.doc(due="2027-04-03")
        doc["items"][0]["quote"] = "We start March 1, 2027 and it must be done before April 3, 2027. The work is 5 days."
        self.assertIsNone(record.date_readings(doc, doc["checks"][0]))


class EngineTests(Project):
    def test_a_missing_engine_is_a_fault_not_a_crash(self):
        lone = os.path.join(self.tmp.name, "lone", "scripts")
        os.makedirs(lone)
        shutil.copy(SCRIPT, lone)
        self.write(document(kitchen()))
        script = os.path.join(lone, "record.py")
        result = self.run_record("check", "--record", self.path, script=script)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("C1: FAIL finishes_by kitchen finish: ENGINE_MISSING", result.stdout)
        explained = json.loads(self.run_record("explain", "--record", self.path, script=script).stdout)
        self.assertIn("ENGINE_MISSING", explained["checks"][0]["fault"])
        self.assertEqual(self.run_record("show", "--record", self.path, script=script).returncode, 0)

    def test_the_installed_layout_runs_from_a_version_named_folder(self):
        installed = os.path.join(self.tmp.name, "0.3.71")
        shutil.copytree(ROOT, installed, ignore=shutil.ignore_patterns("tests", "evals", "web", "__pycache__"))
        self.write(document(kitchen()))
        result = self.run_record("check", "--record", self.path, script=os.path.join(installed, "scripts", "record.py"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("finishes 2027-11-17, 2 workdays to spare", result.stdout)

    def test_a_record_without_the_kind_never_loads_the_engine(self):
        self.write(budget_document(650))
        probe = ("import runpy, sys\n"
                 "sys.argv = ['record.py', 'show', '--record', %r]\n"
                 "try:\n    runpy.run_path(%r, run_name='__main__')\nexcept SystemExit:\n    pass\n"
                 "print(sorted(name for name in sys.modules if name.startswith('_rumbo_engine')))" % (self.path, SCRIPT))
        result = subprocess.run([sys.executable, "-c", probe], text=True, capture_output=True, env=self.env, input="")
        self.assertEqual(result.stdout.splitlines()[-1], "[]", result.stderr)

    def test_a_record_with_the_kind_loads_it_once(self):
        self.write(document(kitchen()))
        probe = ("import runpy, sys\n"
                 "sys.argv = ['record.py', 'check', '--record', %r]\n"
                 "try:\n    runpy.run_path(%r, run_name='__main__')\nexcept SystemExit:\n    pass\n"
                 "print('_rumbo_engine.schedule' in sys.modules)" % (self.path, SCRIPT))
        result = subprocess.run([sys.executable, "-c", probe], text=True, capture_output=True, env=self.env, input="")
        self.assertEqual(result.stdout.splitlines()[-1], "True", result.stderr)


class SlipTests(Project):
    def test_slip_prints_base_and_what_if_and_writes_nothing(self):
        self.write(document(kitchen()))
        before = self.digest()
        result = self.run_record("slip", "--record", self.path, "C1", "--set", "fab.workdays=15",
                                 "--set", "cab.not_before=2027-10-19")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertIn("read-only what-if, nothing written", lines[0])
        self.assertIn("base     finish 2027-11-17, margin +2 workdays, on time", lines[1])
        self.assertIn("what-if  finish 2027-11-24, margin -3 workdays, late", lines[2])
        self.assertIn("hypothetical, not the user's words and never sourced: fab.workdays=15, "
                      "cab.not_before=2027-10-19", lines[3])
        self.assertEqual(self.digest(), before)
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.path))), ["record.json"])

    def test_a_bad_override_is_refused_and_writes_nothing(self):
        self.write(document(kitchen()))
        before = self.digest()
        for bad in ("nope.workdays=2", "fab.workdays=0", "fab.workdays=x", "fab.start=2027-10-11",
                    "cab.not_before=Oct 19", "fab.workdays"):
            result = self.run_record("slip", "--record", self.path, "C1", "--set", bad)
            self.assertEqual(result.returncode, 2, bad)
            self.assertIn("SLIP_BAD_SET", result.stderr, bad)
            self.assertEqual(result.stdout, "", bad)
        self.assertEqual(self.digest(), before)

    def test_a_unicode_digit_is_a_bad_set_not_a_traceback(self):
        self.write(document(kitchen()))
        for digit in ("\u00b2", "\u0661\u0665"):
            result = self.run_record("slip", "--record", self.path, "C1", "--set", "fab.workdays=" + digit)
            self.assertEqual(result.returncode, 2, digit)
            self.assertIn("SLIP_BAD_SET", result.stderr, digit)
            self.assertNotIn("Traceback", result.stderr, digit)

    def test_slip_says_one_workday_in_the_singular(self):
        self.write(document(dict(kitchen(), due="2027-11-18", rule="by")))
        lines = self.run_record("slip", "--record", self.path, "C1").stdout.splitlines()
        self.assertIn("margin +1 workday,", lines[1])

    def test_only_a_finishes_by_check_can_slip(self):
        self.write(budget_document(650))
        result = self.run_record("slip", "--record", self.path, "C1", "--set", "fab.workdays=2")
        self.assertEqual(result.returncode, 2)
        self.assertIn("SLIP_NO_CHECK", result.stderr)

    def test_slip_with_no_override_matches_the_base(self):
        self.write(document(kitchen()))
        lines = self.run_record("slip", "--record", self.path, "C1").stdout.splitlines()
        self.assertEqual(lines[1][8:], lines[2][8:])
        self.assertIn("no changes", lines[3])


class CostTests(Project):
    def median_ms(self, runs=11):
        times = []
        for _ in range(runs):
            start = time.perf_counter()
            # As the prompt hook runs it: hook.py keeps record.py's bytecode, which a direct run compiles each time.
            result = subprocess.run([sys.executable, HOOK, "show", "--record", self.path], input="",
                                    text=True, capture_output=True, env=self.env, timeout=20)
            times.append((time.perf_counter() - start) * 1000)
            self.assertEqual(result.returncode, 0, result.stderr)
        return statistics.median(times)

    def test_the_prompt_hook_on_a_ten_task_schedule_stays_under_110_ms(self):
        self.write(document(kitchen(fab=15), quote(fab=15)))
        self.assertLess(self.median_ms(), 110)


if __name__ == "__main__":
    unittest.main()
