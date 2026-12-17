"""Outcome handoff and Claude Stop compatibility on disposable project files."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")


class OutcomeHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rumbo outcomes ")
        self.addCleanup(self.temp.cleanup)
        self.project = os.path.join(self.temp.name, "project")
        os.makedirs(os.path.join(self.project, ".rumbo"))
        self.record_path = os.path.join(self.project, ".rumbo", "record.json")
        self.report_path = os.path.join(self.project, "report.txt")
        with open(self.report_path, "w", encoding="utf-8") as handle:
            handle.write("verified report\n")
        self.report_sha = self.sha(self.report_path)
        self.transcript = os.path.join(self.temp.name, "transcript.jsonl")
        with open(self.transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "message": {"content": "Build the report and index."}}) + "\n")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.temp.name, "state"))

    @staticmethod
    def sha(path):
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()

    def base(self, outcomes):
        return {
            "version": 1,
            "objective": {"text": "Build the report and index", "quote": "Build the report and index."},
            "target": "the disposable report packet in this project",
            "items": [],
            "checks": [],
            "outcomes": outcomes,
        }

    def verified(self, outcome_id="O1"):
        return {
            "id": outcome_id,
            "text": "Report saved and read back",
            "owner": "worker",
            "acceptance": "report.txt has the reviewed bytes",
            "status": "verified",
            "evidence": "read report.txt after writing it",
            "artifacts": [{"path": "report.txt", "sha256": self.report_sha}],
        }

    @staticmethod
    def runnable(outcome_id="O2"):
        return {
            "id": outcome_id,
            "text": "Index saved and read back",
            "owner": "worker",
            "acceptance": "index.txt names report.txt",
            "status": "runnable",
            "next_action": "write and read back index.txt",
        }

    @staticmethod
    def blocked(outcome_id="O3"):
        return {
            "id": outcome_id,
            "text": "Owner accepts the packet",
            "owner": "project owner",
            "acceptance": "owner decision recorded",
            "status": "blocked",
            "blocker": "owner decision is unavailable to this worker",
            "restart_trigger": "owner records the decision",
        }

    def write(self, document):
        with open(self.record_path, "w", encoding="utf-8") as handle:
            json.dump(document, handle, indent=2)

    def run_cli(self, *args, payload=None, env=None):
        # Always give the child a closed stdin: show reads hook JSON from stdin, and
        # inheriting the test runner's stdin made it wait out the timeout when that
        # stdin was an open pipe.
        return subprocess.run(
            [sys.executable, SCRIPT, *args], input="" if payload is None else payload, text=True,
            capture_output=True, env=env or self.env, timeout=10,
        )

    def handoff(self):
        return self.run_cli("handoff", "--record", self.record_path, "--root", self.project)

    def stop(self, session):
        payload = json.dumps({"session_id": session, "transcript_path": self.transcript})
        return self.run_cli("stop-gate", "--record", self.record_path, payload=payload)

    def test_runnable_row_continues_and_blocks_stop(self):
        self.write(self.base([self.verified(), self.runnable()]))
        handoff = self.handoff()
        report = json.loads(handoff.stdout)
        self.assertEqual((handoff.returncode, report["status"]), (1, "CONTINUE"))
        self.assertEqual(report["outcomes"][1]["next_action"], "write and read back index.txt")
        stop = self.stop("runnable")
        self.assertEqual(stop.returncode, 0, stop.stderr)
        block = json.loads(stop.stdout)
        self.assertEqual(block["decision"], "block")
        self.assertIn("OUTCOME O2: RUNNABLE", block["reason"])

    def test_a_pinned_handoff_refuses_a_record_that_changed_after_review(self):
        # The OpenAI adapter's CLI had this flag; the Claude CLI read it but did not offer it.
        self.write(self.base([self.verified()]))
        pin = self.sha(self.record_path)
        args = ("handoff", "--record", self.record_path, "--root", self.project)
        self.assertEqual(self.run_cli(*args, "--reviewed-record-sha256", pin).returncode, 0)
        changed = self.base([self.verified()])
        changed["outcomes"][0]["owner"] = "another worker"
        self.write(changed)
        refused = self.run_cli(*args, "--reviewed-record-sha256", pin)
        self.assertEqual((refused.returncode, refused.stdout), (2, ""))
        self.assertIn("HANDOFF_RECORD_CHANGED", refused.stderr)
        self.assertIn("INVALID_REVIEW_DIGEST", self.run_cli(*args, "--reviewed-record-sha256", "bad").stderr)
        self.assertEqual(json.loads(self.run_cli(*args).stdout)["outcomes"][0]["owner"], "another worker")

    def test_oversized_stream_record_recovers_on_the_next_request(self):
        self.write(self.base([self.verified()]))
        pin = self.sha(self.record_path)
        with open(self.record_path, "ab") as handle:
            handle.truncate(16 * 1024 * 1024 + 1)
        with subprocess.Popen([sys.executable, SCRIPT, "handoff", "--stream", "--record", self.record_path,
                               "--root", self.project], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, env=self.env) as process:
            process.stdin.write(pin + "\n")
            process.stdin.flush()
            first = json.loads(process.stdout.readline())
            self.assertEqual(first, {"sequence": 1, "exit_code": 2, "errors": ["HANDOFF_RECORD_TOO_LARGE"]})
            self.write(self.base([self.verified()]))
            process.stdin.write(pin + "\n")
            process.stdin.close()
            second = json.loads(process.stdout.readline())
            self.assertEqual((second["sequence"], second["exit_code"], second["report"]["status"]), (2, 0, "COMPLETE"))
            self.assertEqual(process.wait(timeout=5), 2)

    def test_stream_rechecks_record_artifacts_and_project_for_each_request(self):
        self.write(self.base([self.verified()]))
        pin = self.sha(self.record_path)
        alias = os.path.join(self.temp.name, "project-alias")
        os.symlink(self.project, alias, target_is_directory=True)
        args = ["handoff", "--record", self.record_path, "--root", alias]
        with subprocess.Popen([sys.executable, SCRIPT, *args, "--stream"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, env=self.env) as process:
            # A missing flush should fail the test even while the stream stays open.
            timer = threading.Timer(10, process.kill)
            timer.start()
            try:
                def request(digest):
                    process.stdin.write(digest + "\n")
                    process.stdin.flush()
                    return json.loads(process.stdout.readline())

                self.assertEqual(request(pin), {"sequence": 1, "exit_code": 0,
                                                "report": json.loads(self.run_cli(*args).stdout)})
                before = os.stat(self.report_path)
                with open(self.report_path, "w", encoding="utf-8") as handle:
                    handle.write("modified report\n")
                os.utime(self.report_path, ns=(before.st_atime_ns, before.st_mtime_ns))
                self.assertEqual(request(pin)["report"]["outcomes"][0]["artifacts"][0]["state"], "stale")

                self.write(self.base([self.blocked()]))
                self.assertIn("HANDOFF_RECORD_CHANGED", request(pin)["errors"][0])
                pin = self.sha(self.record_path)
                self.assertEqual(request(pin)["report"]["status"], "BOUNDED")
                with open(self.record_path, "wb") as handle:
                    handle.write(b"{unfinished record")
                self.assertEqual(request(pin)["errors"], ["RECORD_UNREADABLE"])

                budget = self.base([self.verified()])
                budget["objective"]["quote"] = "The cost is $10 and the cap is $40."
                budget["outcomes"][0]["required_checks"] = ["C1"]
                budget["checks"] = [{"id": "C1", "kind": "within_budget", "amounts": [10], "total_cap": 40}]
                self.write(budget)
                pin = self.sha(self.record_path)
                checked = request(pin)["report"]["outcomes"][0]["required_checks"]
                self.assertEqual(checked[0]["state"], "passed")
                budget["checks"][0]["amounts"] = [90]
                self.write(budget)
                self.assertIn("HANDOFF_RECORD_CHANGED", request(pin)["errors"][0])
                pin = self.sha(self.record_path)
                checked = request(pin)["report"]["outcomes"][0]["required_checks"]
                self.assertEqual(checked[0]["state"], "failed")

                os.unlink(alias)
                os.symlink(self.temp.name, alias, target_is_directory=True)
                self.assertIn("HANDOFF_PROJECT_CHANGED", request(pin)["errors"][0])
                process.stdin.close()
                self.assertEqual(process.wait(timeout=5), 2)
            finally:
                timer.cancel()
                process.kill()
                timer.join()

    def test_year_boundary_defers_contact_only_for_background_work(self):
        for mode in ("background", "interactive"):
            resume = {"mode": mode, "limits": "No contact" if mode == "background" else "Local review",
                      "recheck": "Inspect the printed dates"}
            doc = self.base([dict(self.runnable(), resume=resume)])
            doc["checks"] = [dict(id="D1", kind="before", first="12-30", second="01-02")]
            self.write(doc)
            for phase in ("prompt", "compact", "stop", "repeat"):
                with self.subTest(mode=mode, phase=phase):
                    if phase in ("stop", "repeat"):
                        text = json.loads(self.stop("year-" + mode).stdout)["reason"]
                    else:
                        payload = {"prompt": "Status?"} if phase == "prompt" else {"source": "compact"}
                        text = self.run_cli("show", "--record", self.record_path,
                                            payload=json.dumps(payload)).stdout
                    self.assertIn("D1", text)
                    if mode == "interactive" and phase == "repeat":
                        self.assertIn("still open", text)
                        continue
                    for value in ("12-30", "01-02", "in the same year", "following year", "both years"):
                        self.assertIn(value, text)
                    if mode == "background":
                        for value in ("worker", resume["limits"], resume["recheck"], "authorized handoff"):
                            self.assertIn(value, text)
                        for advice in ("ask the user", "tell the user", "ask which date", "add one line"):
                            self.assertNotIn(advice, text.lower())
                    else:
                        self.assertIn("ask the user for both years", text)
            self.assertEqual(json.loads(self.handoff().stdout)["status"], "CONTINUE")

    def test_background_stop_repeat_and_compaction_keep_the_limit_without_requesting_contact(self):
        resume = {"mode": "background", "limits": "No messages or UI", "recheck": "Read the index on disk"}
        self.write(self.base([dict(self.runnable(), resume=resume)]))
        for phase in ("stop", "repeat", "compact"):
            with self.subTest(phase=phase):
                if phase == "compact":
                    text = self.run_cli("show", "--record", self.record_path,
                                        payload=json.dumps({"source": "compact", "hook_event_name": "SessionStart"})).stdout
                else:
                    text = json.loads(self.stop("quiet").stdout)["reason"]
                for value in ("worker", "background", resume["limits"], resume["recheck"], "write and read back"):
                    self.assertIn(value, text)
                for advice in ("add one line", "plainly to the user", "ask the user", "tell the user"):
                    self.assertNotIn(advice, text.lower())

    def test_a_repeat_names_a_runnable_outcome_by_its_text(self):
        self.write(self.base([self.runnable()]))
        self.assertIn("OUTCOME O2: RUNNABLE", json.loads(self.stop("repeat").stdout)["reason"])
        repeat = json.loads(self.stop("repeat").stdout)["reason"]
        self.assertIn("OUTCOME O2 (Index saved and read back)", repeat)

    def test_real_blocker_does_not_hide_unrelated_runnable_work(self):
        self.write(self.base([self.blocked(), self.runnable()]))
        report = json.loads(self.handoff().stdout)
        self.assertEqual(report["status"], "CONTINUE")
        self.assertEqual(self.stop("mixed").stdout.startswith('{"decision": "block"'), True)

    def test_blocked_only_is_bounded_and_does_not_block_stop(self):
        self.write(self.base([self.verified(), self.blocked()]))
        handoff = self.handoff()
        report = json.loads(handoff.stdout)
        self.assertEqual((handoff.returncode, report["status"]), (1, "BOUNDED"))
        self.assertEqual(report["outcomes"][1]["restart_trigger"], "owner records the decision")
        self.assertEqual(self.stop("bounded").stdout, "")

    def test_all_current_evidence_is_complete_and_does_not_block_stop(self):
        self.write(self.base([self.verified()]))
        handoff = self.handoff()
        report = json.loads(handoff.stdout)
        self.assertEqual((handoff.returncode, report["status"]), (0, "COMPLETE"))
        self.assertEqual(report["outcomes"][0]["artifacts"][0]["state"], "current")
        self.assertEqual(self.stop("complete").stdout, "")

    def test_handoff_refuses_a_sibling_root_even_if_its_bytes_match(self):
        self.write(self.base([self.verified()]))
        sibling = os.path.join(self.temp.name, "sibling")
        os.makedirs(sibling)
        os.rename(self.report_path, os.path.join(sibling, "report.txt"))
        case_variant = os.path.join(self.project, ".RUMBO", "RECORD.JSON")
        paths = [self.record_path]
        if os.path.exists(case_variant):
            paths.append(case_variant)
        for path in paths:
            with self.subTest(record=path):
                crossed = self.run_cli("handoff", "--record", path, "--root", sibling)
                self.assertEqual((crossed.returncode, crossed.stdout), (2, ""))
                self.assertIn("HANDOFF_PROJECT_MISMATCH", crossed.stderr)
        report = json.loads(self.handoff().stdout)
        self.assertEqual((report["status"], report["outcomes"][0]["artifacts"][0]["state"]),
                         ("CONTINUE", "missing"))

    def test_handoff_accepts_project_directory_alias_and_detached_record(self):
        self.write(self.base([self.verified()]))
        alias = os.path.join(self.temp.name, "project-link")
        os.symlink(self.project, alias, target_is_directory=True)
        detached = os.path.join(self.temp.name, "prior-record.json")
        with open(self.record_path, "rb") as source, open(detached, "wb") as copy:
            copy.write(source.read())
        for path, root in [(self.record_path, alias), (detached, self.project)]:
            with self.subTest(path=path, root=root):
                reply = self.run_cli("handoff", "--record", path, "--root", root)
                self.assertEqual(reply.returncode, 0, reply.stderr)
                self.assertEqual(json.loads(reply.stdout)["status"], "COMPLETE")

    def test_changed_bytes_reopen_only_the_stale_outcome(self):
        self.write(self.base([self.verified(), self.blocked()]))
        with open(self.report_path, "w", encoding="utf-8") as handle:
            handle.write("changed after review\n")
        handoff = self.handoff()
        report = json.loads(handoff.stdout)
        self.assertEqual((handoff.returncode, report["status"]), (1, "CONTINUE"))
        row = report["outcomes"][0]
        self.assertEqual((row["recorded_status"], row["effective_status"]), ("verified", "runnable"))
        self.assertEqual(row["artifacts"][0]["state"], "stale")
        block = json.loads(self.stop("stale").stdout)
        self.assertIn("OUTCOME O1: STALE_EVIDENCE", block["reason"])

    def test_required_checks_reopen_only_the_verified_row_that_needs_their_success(self):
        closed = self.verified("O2")
        closed["text"] = "Report the budget conflict"
        bound = dict(self.verified(), required_checks=["Budget"])
        document = self.base([bound, closed, self.blocked()])
        document["objective"]["quote"] = "The option costs $135 against a $90 budget."
        document["checks"] = [dict(id="Budget", kind="within_budget", amounts=[135], total_cap=90, refs=[])]
        self.write(document)
        with open(self.transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "message": {"content": document["objective"]["quote"]}}) + "\n")
        report = json.loads(self.handoff().stdout)
        self.assertEqual(report["status"], "CONTINUE")
        self.assertEqual([r["effective_status"] for r in report["outcomes"]], ["runnable", "verified", "blocked"])
        check = report["outcomes"][0]["required_checks"][0]
        self.assertEqual((check["id"], check["state"]), ("Budget", "failed"))
        self.assertIn("Budget: FAIL", check["detail"])
        payload = json.dumps(dict(session_id="disclosed", transcript_path=self.transcript,
                                  last_assistant_message="The option costs $135 against the $90 budget."))
        result = self.run_cli("stop-gate", "--record", self.record_path, payload=payload)
        self.assertIn("Budget (failed)", json.loads(result.stdout)["reason"])

    def test_missing_required_check_keeps_every_row_visible_and_recovers(self):
        document = self.base([dict(self.verified(), required_checks=["Cost", "Slot"]), self.blocked()])
        document["objective"]["quote"] = "The cost is $45 within $90. The slot is 9:00 to 10:00 for 60 minutes."
        document["checks"] = [dict(id="Cost", kind="within_budget", amounts=[45], total_cap=90, refs=[])]
        self.write(document)
        report = json.loads(self.handoff().stdout)
        affected, blocked = report["outcomes"]
        self.assertEqual(report["status"], "CONTINUE")
        self.assertEqual([c["state"] for c in affected["required_checks"]], ["passed", "missing"])
        self.assertIn("Slot (missing)", affected["next_action"])
        self.assertEqual((blocked["owner"], blocked["restart_trigger"]), ("project owner", "owner records the decision"))
        document["checks"].append(dict(id="Slot", kind="fits_window", start="09:00", end="10:00",
                                       segments_min=[60], refs=[]))
        self.write(document)
        report = json.loads(self.handoff().stdout)
        self.assertEqual(report["status"], "BOUNDED")
        self.assertEqual([c["state"] for c in report["outcomes"][0]["required_checks"]], ["passed", "passed"])

    def test_unsourced_or_retired_check_does_not_supply_current_evidence(self):
        document = self.base([dict(self.verified(), required_checks=["Old", "Current"])])
        document["objective"]["quote"] = "Respect the $90 cap."
        document["checks"] = [dict(id="Old", kind="within_budget", amounts=[0], total_cap=90, refs=[]),
                              dict(id="Current", kind="within_budget", amounts=[35], total_cap=90,
                                   refs=[], replaces=["Old"])]
        self.write(document)
        report = json.loads(self.handoff().stdout)
        self.assertEqual(report["status"], "CONTINUE")
        self.assertEqual([c["state"] for c in report["outcomes"][0]["required_checks"]], ["retired", "unsourced"])
        document["outcomes"][0]["required_checks"] = ["Current"]
        document["objective"]["quote"] += " The accepted quote is $35."
        self.write(document)
        self.assertEqual(json.loads(self.handoff().stdout)["status"], "COMPLETE")

    def test_invalid_required_check_list_gets_a_structural_diagnostic(self):
        for bad in (None, [], "Cost", ["Cost", "Cost"], [False], [" "]):
            with self.subTest(bad=bad):
                self.write(self.base([dict(self.verified(), required_checks=bad)]))
                result = self.handoff()
                self.assertEqual(result.returncode, 1)
                self.assertIn("RECORD_BAD_REF", result.stdout)

    def test_resume_context_survives_compaction_stale_files_and_a_real_blocker(self):
        resume = {"mode": "background", "limits": "No messages or uploads", "recheck": "Inspect the local index"}
        for row in (self.runnable(), self.blocked(), self.verified()):
            with self.subTest(status=row["status"]):
                doc = self.base([dict(row, resume=resume)])
                self.write(doc)
                if row["status"] == "verified":
                    with open(os.path.join(self.project, row["artifacts"][0]["path"]), "ab") as handle:
                        handle.write(b"changed")
                result = self.handoff()
                report = json.loads(result.stdout)
                outcome = report["outcomes"][0]
                self.assertEqual(outcome["resume"], resume)
                self.assertEqual(outcome["owner"], row["owner"])
                if row["status"] == "blocked":
                    self.assertEqual(report["status"], "BOUNDED")
                    self.assertIsNone(outcome["next_action"])
                else:
                    self.assertEqual(report["status"], "CONTINUE")
                    self.assertIn(row.get("next_action", resume["recheck"]), outcome["next_action"])
                    self.assertIn(resume["limits"], self.stop("limited-" + row["id"]).stdout)
                for long in (False, True):
                    if long:
                        doc["target"] = "long target " * 500
                        self.write(doc)
                    shown = self.run_cli("show", "--record", self.record_path,
                                         payload=json.dumps({"source": "compact", "hook_event_name": "SessionStart"}))
                    for expected in (row["owner"], row["acceptance"], *resume.values()):
                        self.assertIn(expected, shown.stdout)
                    if row["status"] == "verified":
                        self.assertNotIn("): COMPLETE", shown.stdout)
                    if row["status"] == "blocked":
                        self.assertIn(row["restart_trigger"], shown.stdout)

    def test_malformed_resume_context_does_not_silently_discard_a_limit(self):
        valid = {"mode": "background", "limits": "Offline only", "recheck": "Read the index"}
        for value in (False, {}, dict(valid, mode="automatic"), dict(valid, limits=""),
                      dict(valid, limits="x" * 241), dict(valid, recheck="a\nb"), dict(valid, extra="yes")):
            self.write(self.base([dict(self.runnable(), resume=value)]))
            result = self.run_cli("validate", "--record", self.record_path)
            self.assertEqual(result.returncode, 1)
            self.assertIn("resume", result.stderr + result.stdout)

    def test_show_orients_without_claiming_hash_freshness(self):
        self.write(self.base([self.runnable()]))
        result = self.run_cli("show", "--record", self.record_path)
        self.assertIn("Handoff (recorded status; run handoff to verify artifact hashes): CONTINUE", result.stdout)
        self.assertIn("OUTCOME O2 [runnable] owner worker", result.stdout)

    def test_show_prioritizes_runnable_and_blocked_work_past_the_display_cap(self):
        finished = [self.verified("O"+str(i)) for i in range(1,9)]
        self.write(self.base(finished + [self.blocked("O9"), self.runnable("O10")]))
        result = self.run_cli("show", "--record", self.record_path)
        self.assertEqual(result.returncode, 0, result.stderr)
        shown = result.stdout
        self.assertIn("OUTCOME O10 [runnable] owner worker", shown)
        self.assertIn("write and read back index.txt", shown)
        self.assertIn("OUTCOME O9 [blocked] owner project owner", shown)
        self.assertIn("resume when owner records the decision", shown)
        self.assertLess(shown.index("OUTCOME O10 "), shown.index("OUTCOME O9 "))
        self.assertLess(shown.index("OUTCOME O9 "), shown.index("OUTCOME O1 "))
        self.assertIn("... and 2 more outcomes", shown)

    def test_show_keeps_next_action_visible_when_header_and_task_are_long(self):
        finished = [self.verified("O"+str(i)) for i in range(1,9)]
        pending = dict(self.runnable("O10"), text="Long task description. " * 125, owner="next reviewer")
        plan = self.base(finished + [self.blocked("O9"), pending])
        plan["target"] = "Long exact package target. " * 100
        self.write(plan)
        result = self.run_cli("show", "--record", self.record_path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Handoff (recorded status; run handoff to verify artifact hashes): CONTINUE", result.stdout)
        self.assertIn("OUTCOME O10 [runnable] owner next reviewer:", result.stdout)
        self.assertIn("write and read back index.txt", result.stdout)

    def test_invalid_rows_and_escaping_artifacts_are_rejected(self):
        cases = [
            self.base([{"id": "O1", "status": "runnable"}]),
            self.base([{**self.verified(), "artifacts": [{"path": "../outside", "sha256": "0" * 64}]}]),
        ]
        for index, document in enumerate(cases):
            with self.subTest(index=index):
                self.write(document)
                result = self.run_cli("validate", "--record", self.record_path)
                self.assertEqual(result.returncode, 1)
        self.assertIn("RECORD_BAD_PATH", result.stdout)

    def test_legacy_record_has_identical_clean_check_and_stop_behavior(self):
        legacy = {"version": 1, "objective": {"text": "One task", "quote": "One task."},
                  "items": [], "checks": []}
        self.write(legacy)
        with open(self.transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "message": {"content": "One task."}}) + "\n")
        check = self.run_cli("check", "--record", self.record_path)
        self.assertEqual((check.returncode, check.stdout, check.stderr), (0, "", ""))
        self.assertEqual(self.stop("legacy").stdout, "")

    def test_actual_claude_wrapper_blocks_runnable_outcome(self):
        self.write(self.base([self.runnable()]))
        env = dict(self.env, CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_PROJECT_DIR=self.project)
        payload = json.dumps({"session_id": "wrapper", "transcript_path": self.transcript})
        result = subprocess.run(
            [os.path.join(ROOT, "scripts", "stop-gate.sh")], input=payload, text=True,
            capture_output=True, env=env, cwd=self.project, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OUTCOME O2: RUNNABLE", json.loads(result.stdout)["reason"])


if __name__ == "__main__":
    unittest.main()
