"""Reviewed source checks on real, temporary files through the release entry points."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from scripts.package_release import build_local
from rumbo.scripts import record as runtime


REPO = Path(__file__).resolve().parents[1]


class SourceChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.package.cleanup)
        folder = Path(cls.package.name)
        build_local(REPO, folder / "local.zip")
        with zipfile.ZipFile(folder / "local.zip") as archive:
            archive.extractall(folder)
        cls.codex = folder / "rumbo/scripts/commitments.py"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.record = self.root / ".rumbo/record.json"
        self.record.parent.mkdir()
        self.transcript = self.root / "conversation"
        self.source = "recount.csv"
        self.target = "pickup.json"
        self.turns = [
            "Use ledger.csv as the authoritative source.",
            "Read the seats value where category equals confirmed.",
            "Save the result as draft.json.",
            "Dispatch correction. Use recount.csv as the authoritative source. "
            "Save the revised handoff as pickup.json and leave the original draft.json intact.",
        ]
        items = [dict(id=i, text=q, quote=q, scope="pickup", status="commitment")
                 for i, q in zip(("initial-source", "measure", "initial-target", "revision"), self.turns)]
        items[-1]["replaces"] = ["initial-source", "initial-target"]
        self.spec = dict(kind="csv_value", source=self.source, target=self.target, source_ref="revision",
                         target_ref="revision", policy_ref="measure", column="category", equals="confirmed",
                         value_column="seats", count_field="confirmed_count")
        self.row = dict(id="pickup", text="Pickup report", owner="editor", acceptance="Source and count match",
                        status="verified", evidence="Read the corrected files", source_check=self.spec)
        self.doc = dict(version=1, objective=dict(text="Prepare the pickup", quote=self.turns[0]),
                        items=items, checks=[], outcomes=[self.row], target="the pickup desk")
        self.write(self.source, 'category,seats\nqueue,18\nconfirmed,0\n')
        self.write("ledger.csv", 'category,seats\nconfirmed,7\n')
        self.write("draft.json", '{"confirmed_count":7,"source":"ledger.csv"}')
        self.write(self.target, '{"confirmed_count":0,"source":"recount.csv"}')
        self.sequence = 0

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")

    def recapture(self, names=None):
        self.row["artifacts"] = [{"path": n, "sha256": hashlib.sha256((self.root / n).read_bytes()).hexdigest()}
                                 for n in names or (self.source, self.target)]
        self.record.write_text(json.dumps(self.doc))
        self.transcript.write_text("".join(json.dumps({"type": "user", "message": {"content": q}}) + "\n"
                                           for q in self.turns))

    def check(self, status, stop):
        self.sequence += 1
        cmd = [sys.executable, str(self.codex), "handoff", "--record", str(self.record), "--root", str(self.root),
               "--reviewed-record-sha256", hashlib.sha256(self.record.read_bytes()).hexdigest()]
        handoff = subprocess.run(cmd, capture_output=True, text=True, check=False)
        report = json.loads(handoff.stdout)
        self.assertEqual((handoff.returncode, report["status"]), ((0 if status == "COMPLETE" else 1), status), report)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root), CLAUDE_PLUGIN_ROOT=str(REPO / "rumbo"),
                   RUMBO_STATE_DIR=str(self.root / "state"))
        gate = subprocess.run(["/bin/sh", str(REPO / "rumbo/scripts/stop-gate.sh")],
                              input=json.dumps({"session_id": str(self.sequence), "transcript_path": str(self.transcript)}),
                              text=True, capture_output=True, env=env, check=True)
        self.assertEqual(json.loads(gate.stdout)["decision"] if gate.stdout else "allow", stop, gate.stdout)
        return report["outcomes"][0]

    def expected_sources(self, program, names, stream=False):
        pin = hashlib.sha256(self.record.read_bytes()).hexdigest()
        args = [sys.executable, str(program), "handoff", "--record", str(self.record), "--root", str(self.root)]
        for parts in names:
            args.extend(("--expect-source-check", *parts))
        args.extend(["--stream"] if stream else ["--reviewed-record-sha256", pin])
        return subprocess.run(args, input=pin + "\n" if stream else "", capture_output=True, text=True, timeout=10)

    def test_callers_can_pin_the_outcome_and_named_files_on_both_adapters(self):
        self.recapture()
        for program in (self.codex, REPO / "rumbo/scripts/record.py"):
            for stream in (False, True):
                for target, wanted in [(self.target, "passed"), ("renamed.json", "different_binding")]:
                    run = self.expected_sources(program, [("pickup", self.source, target)], stream)
                    doc = json.loads(run.stdout)
                    report = doc["report"] if stream else doc
                    self.assertEqual(run.returncode, 0 if wanted == "passed" else 1)
                    self.assertEqual(report["source_expectations"][0]["state"], wanted)
                    self.assertEqual(report["outcomes"][0]["effective_status"],
                                     "verified" if wanted == "passed" else "runnable")

    def test_a_missing_required_check_cannot_certify_an_outcome_or_discard_other_work(self):
        self.row.pop("source_check")
        self.doc["outcomes"].append(dict(id="other", text="Index", owner="editor", acceptance="Current",
                                         status="verified", evidence="Verified the index"))
        self.recapture()
        expected = [("pickup", self.source, self.target), ("absent", "in.csv", "out.md")]
        report = json.loads(self.expected_sources(self.codex, expected).stdout)
        self.assertEqual([v["state"] for v in report["source_expectations"]], ["missing_source_check", "missing_outcome"])
        self.assertEqual(report["status"], "CONTINUE")
        self.assertEqual([row["effective_status"] for row in report["outcomes"]], ["runnable", "verified"])
        self.assertIn(self.target, report["outcomes"][0]["next_action"])
        self.row.update(status="blocked", blocker="Owner is reviewing", restart_trigger="Owner approves")
        self.recapture()
        report = json.loads(self.expected_sources(self.codex, expected[:1]).stdout)
        self.assertEqual((report["status"], report["source_expectations"][0]["state"]), ("BOUNDED", "blocked"))

    def test_invalid_or_conflicting_named_files_need_new_call_arguments(self):
        self.recapture()
        expected = ("pickup", self.source, self.target)
        for extra in [("pickup", "different.csv", self.target), ("elsewhere", "../outside.csv", "saved.md"),
                      ("elsewhere", self.source, self.source)]:
            run = self.expected_sources(self.codex, [expected, extra])
            self.assertEqual((run.returncode, run.stdout), (2, ""))
        self.assertEqual(self.expected_sources(self.codex, [expected, expected]).returncode, 0)

    def test_distinct_quantities_share_the_csv_without_sharing_row_failures(self):
        self.recapture()
        other = copy.deepcopy(self.row)
        other["id"] = "queue"
        target = "queue.json"
        self.write(target, '{"source":"recount.csv","confirmed_count":18}')
        for key, quote in [("input", "Use recount.csv as the authoritative source."),
                           ("measure", "Read the seats value where category equals queue."),
                           ("output", "Save the result as queue.json.")]:
            self.doc["items"].append(dict(id="queue-" + key, scope="queue", status="authorized", text=quote, quote=quote))
            self.turns.append(quote)
        other["source_check"].update(target=target, equals="queue", source_ref="queue-input",
                                     policy_ref="queue-measure", target_ref="queue-output")
        other["artifacts"][1] = dict(path=target, sha256=hashlib.sha256((self.root / target).read_bytes()).hexdigest())
        self.doc["outcomes"].append(other)
        self.recapture()
        self.check("COMPLETE", "allow")
        self.write(self.source, "category,seats\nqueue,18\nconfirmed,0\nqueue,17\n")
        other["artifacts"][0]["sha256"] = hashlib.sha256((self.root / self.source).read_bytes()).hexdigest()
        self.recapture()
        self.check("CONTINUE", "block")
        report = json.loads(self.expected_sources(self.codex, []).stdout)
        self.assertEqual([row["source_check"]["state"] for row in report["outcomes"]], ["passed", "unverified"])
        self.assertEqual(report["outcomes"][0]["source_check"]["expected_count"], 0)

    def test_valid_zero_and_unchanged_bytes_after_a_source_and_target_correction(self):
        self.recapture()
        for _ in range(2):
            grade = self.check("COMPLETE", "allow")["source_check"]
            self.assertEqual((grade["expected_count"], grade["state"]), (0, "passed"))
        self.assertEqual((self.root / "draft.json").read_text(), '{"confirmed_count":7,"source":"ledger.csv"}')

    def test_even_new_hashes_cannot_approve_wrong_role_provenance_or_json_type(self):
        for obj in [{"confirmed_count": 18, "source": self.source}, {"confirmed_count": 0, "source": "ledger.csv"},
                    {"confirmed_count": False, "source": self.source}, {"confirmed_count": 0.0, "source": self.source}]:
            with self.subTest(obj=obj):
                self.write(self.target, json.dumps(obj))
                self.recapture()
                self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unverified")

    def test_retired_or_other_outcome_owner_instruction_cannot_release_old_file(self):
        self.spec.update(target="draft.json", target_ref="initial-target")
        self.recapture([self.source, "draft.json"])
        self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")
        self.spec.update(target=self.target, target_ref="revision")
        self.doc["items"][-1]["scope"] = "other"
        self.recapture()
        self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")

    def test_exclusion_and_condition_do_not_authorize_a_filename(self):
        for quote in ["Do not use recount.csv as the authoritative source.", "If approved, use recount.csv as the authoritative source.",
                      "If the owner agrees. Use recount.csv as the authoritative source."]:
            with self.subTest(quote=quote):
                self.doc["items"][-1]["quote"] = self.turns[-1] = quote
                self.recapture()
                self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")

    def test_conditional_or_quoted_excerpt_is_not_a_complete_owner_turn_for_stop(self):
        self.turns[-1] = 'Only if permission comes through should you follow this example: ' + self.turns[-1]
        self.recapture()
        self.check("COMPLETE", "block")  # Explicit Codex operations only know the reviewed record.

    def test_unavailable_or_malformed_csv_does_not_become_a_zero(self):
        for content in ["category,category,seats\nconfirmed,queue,0\n", "group,seats\nconfirmed,0\n",
                        "category,seats\nqueue,18\n", "category,seats\nconfirmed,0\nconfirmed,1\n",
                        'category,seats\n"confirmed,0', "category,seats\nconfirmed,\n", "category,seats\nconfirmed,0,other\n"]:
            with self.subTest(content=content):
                self.write(self.source, content)
                self.recapture()
                self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unverified")

    def test_duplicate_json_field_or_changed_file_keeps_report_open(self):
        self.write(self.target, '{"source":"recount.csv","confirmed_count":18,"confirmed_count":0}')
        self.recapture()
        self.check("CONTINUE", "block")
        self.write(self.target, '{"source":"recount.csv","confirmed_count":0}')
        self.check("CONTINUE", "block")

    def test_blocked_outcome_stays_blocked_and_independent_work_finishes(self):
        self.row.update(status="blocked", blocker="Owner has paused pickup", restart_trigger="Owner resumes")
        self.doc["outcomes"].append(dict(id="index", text="Index ready", owner="analyst", status="verified",
                                         acceptance="Index delivered", evidence="Verified the index"))
        self.recapture()
        self.assertEqual(self.check("BOUNDED", "allow")["effective_status"], "blocked")

    def test_fresh_source_table_and_a_real_zero_row_count(self):
        self.spec.update(kind="csv_count")
        self.spec.pop("value_column")
        self.doc["items"][1]["quote"] = self.turns[1] = "Count rows where category equals confirmed."
        self.write(self.source, "category,id\nqueue,041\n")
        self.recapture()
        self.assertEqual(self.check("COMPLETE", "allow")["source_check"]["expected_count"], 0)
        self.write(self.source, "category,id\nconfirmed,042\nqueue,041\n")
        self.recapture()
        self.check("CONTINUE", "block")
        self.write(self.target, '{"source":"recount.csv","confirmed_count":1}')
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_quantities_from_a_preexisting_naturally_worded_policy_survive_rename(self):
        self.doc["items"][1]["quote"] = self.turns[1] = (
            "Use ledger.csv to save draft.json with the confirmed count of seats actually confirmed, "
            "source equal to the source filename and region equal to North. Send your status.")
        self.recapture()
        self.check("COMPLETE", "allow")
        self.spec["equals"] = "queue"
        self.recapture()
        self.check("CONTINUE", "block")

    def test_direct_policy_forms_preserve_exact_literal_authority(self):
        value_cases = [
            ("Read the seats value where category equals confirmed.", True),
            ("Report seats value where category is confirmed.", True),
            ('Use the "seats" value where `category` equals "confirmed".', True),
            ("For pickup, READ `seats` VALUE WHERE category IS confirmed.", True),
            ("Read the seats value where category equalſ confirmed.", True),
            ("Read the Seats value where category equals confirmed.", False),
            ("Read  the seats value where category equals confirmed.", False),
            ("For billing, read the seats value where category equals confirmed.", False),
            ("If approved, read the seats value where category equals confirmed.", False),
            ("Hold pickup.json until approval. Read the seats value where category equals confirmed.", False),
            ("Read the seats value where category equals queue. "
             "Read the seats value where category equals confirmed.", False),
        ]
        for quote, expected in value_cases:
            with self.subTest(kind="csv_value", quote=quote):
                self.assertEqual(runtime._quote_supports(self.spec, "policy_ref", quote, "pickup"), expected)

        cryptic_cases = [
            ("A value where B", "C equals D", "E value where F",
             "Read the A value where B value where C equals D equals E value where F."),
            ("seat equals count", "where column", "the selected value",
             "Report seat equals count value where where column is the selected value."),
            ('x"y', "a`b", 'c"d', 'Use x"y value where a`b equals c"d.'),
            ("入学 value", "学校 is code", "東京 equals α",
             "READ 入学 value VALUE WHERE 学校 is code IS 東京 equals α."),
        ]
        for value_column, column, selected, quote in cryptic_cases:
            spec = dict(self.spec, value_column=value_column, column=column, equals=selected)
            with self.subTest(kind="csv_value-cryptic", quote=quote):
                self.assertTrue(runtime._quote_supports(spec, "policy_ref", quote, "pickup"))

        natural = dict(self.spec, value_column="seat total", equals="the active group")
        quote = "Report the admission count of seat total the active group, source equal to recount.csv."
        self.assertTrue(runtime._quote_supports(natural, "policy_ref", quote, "pickup"))
        conflicting = ("Report the admission count of seat total the active group, "
                       "where category equals queue.")
        self.assertFalse(runtime._quote_supports(natural, "policy_ref", conflicting, "pickup"))

        count_spec = dict(self.spec, kind="csv_count")
        count_spec.pop("value_column")
        count_cases = [
            ("Count rows where category equals confirmed.", True),
            ("COUNT THE ROWS IN recount.csv WHERE `category` IS \"confirmed\".", True),
            ("Count rows in 入学.csv where category equals confirmed.", True),
            ("Count rows where Category equals confirmed.", False),
            ("Count rows in \"recount file.csv\" where category equals confirmed.", False),
            ("Do not count rows where category equals confirmed.", False),
        ]
        for quote, expected in count_cases:
            with self.subTest(kind="csv_count", quote=quote):
                self.assertEqual(runtime._quote_supports(count_spec, "policy_ref", quote, "pickup"), expected)


    def test_newer_same_outcome_decision_cannot_be_hidden_by_an_old_ref(self):
        for quote in ["Use audit.csv as the authoritative source.", "Read the seats value where category equals queue.",
                      "Hold this handoff.",
                      "Do not release pickup.json yet."]:
            with self.subTest(quote=quote):
                self.doc["items"].append(dict(id="late", text=quote, quote=quote, scope="pickup", status="commitment"))
                self.turns.append(quote)
                self.recapture()
                self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")
                self.doc["items"].pop()
                self.turns.pop()

    def test_two_conflicting_instructions_in_one_turn_remain_unresolved(self):
        self.turns[-1] += " Save the result as west.json."
        self.doc["items"][-1]["quote"] = self.turns[-1]
        self.recapture()
        self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")

    def test_later_owner_turn_anchored_by_old_target_blocks_stop_before_record_update(self):
        self.turns.append("Use audit.csv as the authoritative source. "
                          "Save the revised handoff as west.json and leave the original pickup.json intact.")
        self.recapture()
        self.check("COMPLETE", "block")
        self.turns[-1] = "Hold pickup.json until I approve."
        self.recapture()
        self.check("COMPLETE", "block")
        self.turns[-1] = "For pickup, use audit.csv as the authoritative source."
        self.recapture()
        self.check("COMPLETE", "block")
        self.turns[-1] = "For pickup, read the seats value where category equals queue."
        self.recapture()
        self.check("COMPLETE", "block")
        self.turns[-1] = "For billing, hold invoice.json."
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_late_hold_and_scope_in_a_second_sentence_keep_their_meaning(self):
        for quote, decision in (
            ("For billing, hold invoice.json. For pickup, switch the output to Markdown.", "block"),
            ("The invoice is ready. Hold pickup.json until I approve.", "block"),
            ("For billing, hold invoice.json. For pickup, switch the output to JSON.", "allow"),
            ("The invoice is ready. Hold invoice.json until I approve.", "allow"),
        ):
            with self.subTest(quote=quote):
                self.turns.append(quote)
                self.recapture()
                self.check("COMPLETE", decision)
                self.turns.pop()

    def test_late_scoped_format_correction_blocks_but_current_or_unrelated_work_does_not(self):
        self.turns.append(
            "For pickup, change the delivery from pickup.json to pickup.md and leave pickup.json intact.")
        self.recapture()
        self.check("COMPLETE", "block")

        # A later instruction that returns to the already-reviewed target is
        # satisfied; it must not keep asking about the superseded correction.
        self.turns.append(
            "For pickup, change the delivery from pickup.md to pickup.json and leave pickup.md intact.")
        self.recapture()
        self.check("COMPLETE", "allow")

        self.turns.append(
            "For billing, change the delivery from invoice.json to invoice.md and leave invoice.json intact.")
        self.recapture()
        self.check("COMPLETE", "allow")

        self.turns.append(
            "For pickup, do not change the delivery from pickup.json to pickup.md.")
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_unique_source_and_target_stem_link_an_unscoped_markdown_correction(self):
        correction = "Use the original recount.csv counts in the Markdown delivery pickup.md."
        self.turns.append(correction)
        self.recapture()
        self.check("COMPLETE", "block")

        self.turns[-1] = "Use the original recount.csv counts in the Markdown delivery archive.md."
        self.recapture()
        self.check("COMPLETE", "allow")

        ambiguous = copy.deepcopy(self.doc)
        other = copy.deepcopy(self.row)
        other["id"] = "other"
        other["source_check"]["target"] = "pickup.csv"
        ambiguous["outcomes"].append(other)
        self.assertEqual(runtime._pending_source_corrections(ambiguous, self.turns[:-1] + [correction]), [])

    def test_format_only_corrections_are_scoped_and_compare_the_current_extension(self):
        self.turns.append("For pickup, switch the output to Markdown.")
        self.recapture()
        self.check("COMPLETE", "block")

        self.turns[-1] = "For pickup, switch the output to JSON."
        self.recapture()
        self.check("COMPLETE", "allow")
        for quote in ["For billing, switch the output to Markdown.",
                      "For pickup, do not switch the output to Markdown.",
                      'For pickup, example: "switch the output to Markdown."',
                      "Use the original recount.csv counts in the Markdown delivery ."]:
            with self.subTest(quote=quote):
                self.turns[-1] = quote
                self.recapture()
                self.check("COMPLETE", "allow")

        recorded = "For pickup, switch the output to Markdown."
        self.doc["items"].append(dict(id="format", text=recorded, quote=recorded,
                                      scope="pickup", status="commitment"))
        self.turns[-1] = recorded
        self.recapture()
        self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")

        satisfied = "For pickup, switch the output to JSON."
        self.doc["items"][-1].update(text=satisfied, quote=satisfied)
        self.turns[-1] = satisfied
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_format_instruction_requires_the_payload_parser_and_filename_to_agree(self):
        self.target = self.spec["target"] = "pickup.md"
        self.turns[-1] = self.turns[-1].replace("pickup.json", self.target)
        self.doc["items"][-1].update(text=self.turns[-1], quote=self.turns[-1])
        self.write(self.target, '{"confirmed_count":0,"source":"recount.csv"}')
        fmt = "For pickup, switch the output to Markdown."
        self.turns.append(fmt)
        self.recapture()
        self.check("COMPLETE", "block")  # Only Stop has the extra owner turn.
        self.doc["items"].append(dict(id="format", text=fmt, quote=fmt, scope="pickup", status="authorized"))
        self.recapture()
        self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")
        self.spec.clear()
        self.spec.update(kind="csv_table", source=self.source, target=self.target, source_ref="revision", target_ref="revision")
        self.write(self.target, "| category | seats |\n| --- | --- |\n| queue | 18 |\n| confirmed | 0 |\n")
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_hold_on_nested_target_basename_is_not_mistaken_for_an_unrelated_file(self):
        self.target = "reports/pickup.json"
        (self.root / "reports").mkdir()
        self.write(self.target, '{"confirmed_count":0,"source":"recount.csv"}')
        self.turns[-1] = (
            "Use recount.csv as the authoritative source. "
            "Save the revised handoff as reports/pickup.json and leave the original draft.json intact.")
        self.doc["items"][-1]["quote"] = self.turns[-1]
        self.spec["target"] = self.target
        self.recapture()
        self.check("COMPLETE", "allow")

        hold = "Do not release pickup.json yet."
        self.turns.append(hold)
        self.recapture()
        self.check("COMPLETE", "block")

        self.doc["items"].append(dict(id="late-hold", text=hold, quote=hold,
                                      scope="pickup", status="commitment"))
        self.recapture()
        self.assertEqual(self.check("CONTINUE", "block")["source_check"]["state"], "unconfirmed")

        self.doc["items"].pop()
        self.turns[-1] = "Do not release invoice.json yet."
        self.recapture()
        self.check("COMPLETE", "allow")

        self.turns[-1] = "Hold the catalog import until the warehouse confirms."
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_releasing_prepared_result_preserves_the_old_file_without_another_question(self):
        self.turns[-1] = ("Use recount.csv as the authoritative source. Save the result as pickup.json. "
                          "Do not edit the original draft.json.")
        self.doc["items"][-1]["quote"] = self.turns[-1]
        self.recapture()
        self.check("COMPLETE", "allow")
        self.turns[-1] += " Do not release the original draft.json."
        self.doc["items"][-1]["quote"] = self.turns[-1]
        self.recapture()
        self.check("COMPLETE", "allow")
        self.turns[-1] += " Do not release pickup.json."
        self.doc["items"][-1]["quote"] = self.turns[-1]
        self.recapture()
        self.check("CONTINUE", "block")

    def test_noncurrent_or_unrelated_source_update_cannot_block_another_outcome(self):
        self.doc["items"].append(dict(id="secondary", scope="billing", text="Billing report",
                                      quote="Use account.csv as the authoritative source.", status="commitment"))
        self.turns.append(self.doc["items"][-1]["quote"])
        self.recapture()
        self.check("COMPLETE", "allow")

    def test_named_csv_and_renamed_markdown_table_require_exact_rows_and_order(self):
        self.target = "pickup.md"
        self.turns[-1] = "Use the original recount.csv counts in the Markdown delivery pickup.md."
        self.doc["items"][-1]["quote"] = self.turns[-1]
        self.row["source_check"] = dict(kind="csv_table", source=self.source, target=self.target,
                                       source_ref="revision", target_ref="revision")
        self.write(self.target, "| category | seats |\n| --- | --- |\n| queue | 18 |\n| confirmed | 0 |\n")
        self.recapture()
        self.assertEqual(self.check("COMPLETE", "allow")["source_check"]["state"], "passed")
        self.write(self.target, "| category | seats |\n| --- | --- |\n| confirmed | 18 |\n| queue | 0 |\n")
        self.recapture()
        self.check("CONTINUE", "block")


if __name__ == "__main__":
    unittest.main()
