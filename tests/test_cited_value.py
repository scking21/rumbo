"""Opt-in cited CSV quantities through both explicit local adapters."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from scripts.package_release import build_local
from rumbo.scripts import record as runtime


REPO = Path(__file__).resolve().parents[1]
PUBLISHER = "https://data.example.edu/releases/current.csv"


class CitedValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.package.cleanup)
        folder = Path(cls.package.name)
        build_local(REPO, folder / "local.zip")
        with zipfile.ZipFile(folder / "local.zip") as archive:
            archive.extractall(folder)
        cls.adapters = (REPO / "rumbo/scripts/record.py", folder / "rumbo/scripts/commitments.py")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.record = self.root / ".rumbo/record.json"
        self.record.parent.mkdir()
        self.source = "published.csv"
        self.target = "answer.json"
        self.items = [
            self.item("source", "Use published.csv as the authoritative source."),
            self.item("measure", "Read the quantity value where id equals α."),
            self.item("target", "Save the result as answer.json."),
        ]
        self.spec = {
            "kind": "csv_cited_value", "source": self.source, "target": self.target,
            "source_ref": "source", "target_ref": "target", "policy_ref": "measure",
            "column": "id", "equals": "α", "value_column": "quantity", "count_field": "count",
            "publisher_url": PUBLISHER, "release": "2026-final", "blank_policy": "reject",
        }
        self.row = {
            "id": "answer", "text": "Cited answer", "owner": "analyst", "status": "verified",
            "acceptance": "The selected published cell and citation match", "evidence": "Reviewed both files",
            "source_check": self.spec,
        }
        self.doc = {
            "version": 1, "objective": {"text": "Report a cited quantity", "quote": "Report a cited quantity."},
            "items": self.items, "checks": [], "outcomes": [self.row], "target": "the cited answer",
        }
        self.set_source('id,quantity,other,note\r\nα,0,0,"first\u2028section\r\nsecond"\r\nβ,0,0,plain\r\n')
        self.write_target(0, self.citation("α", 2, "quantity", 2, "0",
                                          'α,0,0,"first\u2028section\r\nsecond"'.encode()))

    def item(self, item_id, quote, scope="answer"):
        return {"id": item_id, "text": quote, "quote": quote, "scope": scope, "status": "authorized"}

    def set_source(self, text):
        (self.root / self.source).write_bytes(text.encode("utf-8"))

    def citation(self, selector, line, column, position, raw_value, row_bytes):
        return {
            "artifact": self.source,
            "source_sha256": hashlib.sha256((self.root / self.source).read_bytes()).hexdigest(),
            "publisher_url": self.spec["publisher_url"],
            "release": self.spec["release"],
            "source_start_line": line,
            "row_selector": {"column": self.spec["column"], "equals": selector},
            "column": column,
            "column_1_based": position,
            "raw_value": raw_value,
            "row_sha256": hashlib.sha256(row_bytes).hexdigest(),
        }

    def write_target(self, value, citation, include_count=True, **extra):
        obj = {"source": self.source, "citation": citation, **extra}
        if include_count:
            obj["count"] = value
        (self.root / self.target).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def recapture(self):
        self.row["artifacts"] = [
            {"path": name, "sha256": hashlib.sha256((self.root / name).read_bytes()).hexdigest()}
            for name in (self.source, self.target)
        ]
        self.record.write_text(json.dumps(self.doc, ensure_ascii=False), encoding="utf-8")

    def run_handoff(self, program, expect=True, stream=False, cell=()):
        self.recapture()
        digest = hashlib.sha256(self.record.read_bytes()).hexdigest()
        command = [sys.executable, str(program), "handoff", "--record", str(self.record),
                   "--root", str(self.root)]
        if expect:
            command.extend(("--expect-cited-value", "answer", self.source, self.target, *cell))
        command.extend(("--stream",) if stream else ("--reviewed-record-sha256", digest))
        result = subprocess.run(command, input=digest + "\n" if stream else "", text=True,
                                capture_output=True, timeout=10)
        parsed = json.loads(result.stdout)
        return result, parsed["report"] if stream else parsed

    def test_cited_output_field_and_citation_are_distinct(self):
        self.spec["count_field"] = "citation"
        self.assertTrue(any("reserve the citation field" in item for item in runtime.validate_record(self.doc)))

    def test_json_cell_expectation_preserves_leading_dashes(self):
        self.spec["equals"] = "--confirmed"
        self.items[1]["text"] = self.items[1]["quote"] = "Read the quantity value where id equals --confirmed."
        self.set_source("id,quantity\n--confirmed,0\n")
        self.write_target(0, self.citation("--confirmed", 2, "quantity", 2, "0", b"--confirmed,0"))
        self.recapture()
        wanted = ["answer", self.source, self.target, "id", "--confirmed", "quantity", self.spec["count_field"]]
        for program in self.adapters:
            result = subprocess.run([sys.executable, str(program), "handoff", "--record", str(self.record),
                                     "--root", str(self.root), "--expect-cited-value", json.dumps(wanted)],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["cited_value_expectations"][0]["state"], "passed")

    def edition_request(self):
        self.recapture()
        fields = {key: self.spec[key] for key in ("source", "target", "column", "equals", "value_column",
                  "count_field", "publisher_url", "release", "blank_policy")}
        fields.update(outcome="answer", source_sha256=hashlib.sha256((self.root / self.source).read_bytes()).hexdigest())
        return {"reviewed_record_sha256": hashlib.sha256(self.record.read_bytes()).hexdigest(), "receipt": fields}

    def test_changing_edition_stream_checks_each_request_and_recovers_after_invalid_lines(self):
        request = self.edition_request()
        receipt = request["receipt"]
        for program in self.adapters:
            command = [sys.executable, str(program), "handoff", "--record", str(self.record),
                       "--root", str(self.root), "--stream-cited-value", "answer"]
            other = dict(request, receipt=dict(receipt, release="previous"))
            wrong_outcome = dict(request, receipt=dict(receipt, outcome="independent"))
            incomplete = dict(request, receipt={k: v for k, v in receipt.items() if k != "blank_policy"})
            bad_pin = dict(request, reviewed_record_sha256=None)
            stale_pin = dict(request, reviewed_record_sha256="0" * 64)
            lines = [json.dumps(request), json.dumps(other), json.dumps(wrong_outcome), json.dumps(incomplete),
                     json.dumps(bad_pin), json.dumps(stale_pin), "x" * 70000,
                     '{"receipt":{},' + json.dumps(request)[1:], json.dumps(request)]
            proc = subprocess.run(command, input="\n".join(lines) + "\n", text=True, capture_output=True, timeout=10)
            self.assertEqual((proc.returncode, proc.stderr), (2, ""))
            results = [json.loads(line) for line in proc.stdout.splitlines()]
            self.assertEqual([r["sequence"] for r in results], list(range(1, len(lines) + 1)))
            self.assertEqual([r["exit_code"] for r in results], [0, 1, 2, 2, 2, 2, 2, 2, 0])
            self.assertEqual(results[1]["report"]["cited_value_expectations"][0]["state"], "different_edition")
            self.assertIn("HANDOFF_RECORD_CHANGED", results[5]["errors"][0])
            self.assertEqual(results[0]["report"], results[-1]["report"])

    def test_stream_preserves_other_fixed_guards_and_rejects_double_assignment(self):
        request = self.edition_request()
        for program in self.adapters:
            base = [sys.executable, str(program), "handoff", "--record", str(self.record),
                    "--root", str(self.root), "--stream-cited-value", "answer"]
            for option in ("--expect-cited-value", "--expect-source-check"):
                duplicate = subprocess.run(base + [option, "answer", self.source, self.target],
                                           capture_output=True, text=True, timeout=10)
                self.assertEqual(duplicate.returncode, 2)
                self.assertIn("INVALID_STREAM_OUTCOME", duplicate.stderr)
            fixed = subprocess.run(base + ["--expect-cited-value", "separate", "other.csv", "other.json"],
                                   input=json.dumps(request) + "\n", text=True, capture_output=True, timeout=10)
            self.assertEqual(fixed.returncode, 1)
            report = json.loads(fixed.stdout)["report"]
            self.assertEqual(report["status"], "CONTINUE")
            self.assertEqual({r["outcome"]: r["state"] for r in report["cited_value_expectations"]},
                             {"answer": "passed", "separate": "missing_outcome"})

    def test_complete_edition_receipt_reopens_matching_filenames_with_stale_source_identity(self):
        fields = {key: self.spec[key] for key in (
            "source", "target", "column", "equals", "value_column", "count_field",
            "publisher_url", "release", "blank_policy"
        )}
        fields.update(outcome="answer", source_sha256=hashlib.sha256((self.root / self.source).read_bytes()).hexdigest())
        self.recapture()
        for program in self.adapters:
            base = [sys.executable, str(program), "handoff", "--record", str(self.record), "--root", str(self.root)]
            for mod in ({}, {"source_sha256": "0" * 64}, {"publisher_url": PUBLISHER + "?edition=old"},
                        {"release": "old"}, {"blank_policy": "null" if fields["blank_policy"] == "reject" else "reject"}):
                with self.subTest(program=program, mod=mod):
                    command = base + ["--expect-cited-value", json.dumps({**fields, **mod})]
                    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
                    report = json.loads(result.stdout)
                    self.assertEqual(report["status"], "CONTINUE" if mod else "COMPLETE")
                    check = report["cited_value_expectations"][0]
                    self.assertEqual(check["state"], "different_edition" if mod else "passed")
                    self.assertEqual(check["requested_edition"]["source_sha256"], mod.get("source_sha256", fields["source_sha256"]))
            edition_only = dict(fields)
            del edition_only["blank_policy"]
            result = subprocess.run(base + ["--expect-cited-value", json.dumps(edition_only)],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(json.loads(result.stdout)["status"], "COMPLETE")
            incomplete = dict(fields)
            del incomplete["source_sha256"]
            malformed = [json.dumps(incomplete), json.dumps(dict(fields, extra=1)),
                         json.dumps(dict(fields, source_sha256="abc")), json.dumps(dict(fields, publisher_url="http://[")),
                         json.dumps(fields)[:-1] + ', "release":"twice"}']
            for encoded in malformed:
                result = subprocess.run(base + ["--expect-cited-value", encoded], capture_output=True, text=True, timeout=10)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn("INVALID_CITED_VALUE_EXPECTATION", result.stderr)

    def test_verified_cell_can_repair_a_target_on_the_final_attempt(self):
        for program in self.adapters:
            with self.subTest(program=program):
                self.write_target(0, {"column": "other"})
                _, report = self.run_handoff(program)
                check = report["outcomes"][0]["source_check"]
                self.assertEqual((report["status"], check["state"]), ("CONTINUE", "unverified"))
                self.assertEqual(check["expected_citation"]["column"], self.spec["value_column"])
                self.write_target(check["expected_count"], check["expected_citation"])
                _, repaired = self.run_handoff(program)
                self.assertEqual(repaired["status"], "COMPLETE")
                self.assertNotIn("expected_citation", repaired["outcomes"][0]["source_check"])

    def test_wrong_requested_cell_suppresses_repair_from_the_old_cell(self):
        self.write_target(0, {"column": "other"})
        fields = (self.spec["column"], "different", self.spec["value_column"], self.spec["count_field"])
        for program in self.adapters:
            _, report = self.run_handoff(program, cell=fields)
            self.assertEqual(report["cited_value_expectations"][0]["state"], "different_cell")
            self.assertNotIn("expected_citation", report["outcomes"][0]["source_check"])

    def test_unavailable_cell_produces_no_repair_citation(self):
        self.set_source("id,quantity,other,note\nnonmatching,1,1,test\n")
        self.write_target(1, {"column": "other"})
        _, report = self.run_handoff(self.adapters[0])
        self.assertEqual(report["status"], "CONTINUE")
        self.assertNotIn("expected_citation", report["outcomes"][0]["source_check"])

    def test_same_files_must_match_the_latest_requested_cell(self):
        fields = tuple(self.spec[k] for k in ("column", "equals", "value_column", "count_field"))
        for program in self.adapters:
            for stream in (True, False):
                _, report = self.run_handoff(program, stream=stream, cell=fields)
                self.assertEqual(report["status"], "COMPLETE")
                for position in range(len(fields)):
                    different = list(fields)
                    different[position] += "_updated"
                    result, report = self.run_handoff(program, stream=stream, cell=different)
                    self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
                    self.assertEqual(report["cited_value_expectations"][0]["state"], "different_cell")

    def test_valid_non_ascii_multiline_crlf_zero_and_caller_metadata(self):
        # U+2028 is data, not a physical CSV line; the internal CRLF is part of the row hash.
        self.write_target(0, self.citation("α", 2, "quantity", 2, "0",
                                          'α,0,0,"first\u2028section\r\nsecond"'.encode()),
                          publisher_url="https://untrusted.invalid/from-target")
        for program in self.adapters:
            for stream in (False, True):
                with self.subTest(program=program, stream=stream):
                    result, report = self.run_handoff(program, stream=stream)
                    self.assertEqual((result.returncode, report["status"]), (0, "COMPLETE"), result.stderr)
                    check = report["outcomes"][0]["source_check"]
                    self.assertEqual((check["state"], check["expected_count"]), ("passed", 0))
                    self.assertEqual(report["cited_value_expectations"][0]["state"], "passed")

    def test_equal_value_wrong_row_column_release_or_digest_is_rejected(self):
        correct = self.citation("α", 2, "quantity", 2, "0",
                                'α,0,0,"first\u2028section\r\nsecond"'.encode())
        wrongs = []
        wrong = copy.deepcopy(correct)
        wrong.update(source_start_line=4, row_selector={"column": "id", "equals": "β"},
                     row_sha256=hashlib.sha256("β,0,0,plain".encode()).hexdigest())
        wrongs.append(wrong)
        wrong = copy.deepcopy(correct)
        wrong.update(column="other", column_1_based=3)
        wrongs.append(wrong)
        wrong = copy.deepcopy(correct)
        wrong["release"] = "2026-provisional"
        wrongs.append(wrong)
        wrong = copy.deepcopy(correct)
        wrong["source_sha256"] = "0" * 64
        wrongs.append(wrong)
        for citation in wrongs:
            with self.subTest(citation=citation):
                self.write_target(0, citation)
                result, report = self.run_handoff(self.adapters[0])
                self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
                self.assertEqual(report["outcomes"][0]["source_check"]["state"], "unverified")

    def test_blank_null_is_distinct_from_missing_blank_rejection_and_zero(self):
        self.set_source("id,quantity\r\nα,\r\n")
        self.spec["blank_policy"] = "null"
        citation = self.citation("α", 2, "quantity", 2, "", "α,".encode())
        self.write_target(None, citation)
        result, report = self.run_handoff(self.adapters[0])
        self.assertEqual((result.returncode, report["outcomes"][0]["source_check"]["expected_count"]), (0, None))

        self.write_target(None, citation, include_count=False)
        self.assertEqual(self.run_handoff(self.adapters[0])[1]["status"], "CONTINUE")

        self.spec["blank_policy"] = "reject"
        self.write_target(None, citation)
        self.assertEqual(self.run_handoff(self.adapters[0])[1]["status"], "CONTINUE")

        self.spec["blank_policy"] = "null"
        self.spec["equals"] = "missing"
        self.items[1].update(text="Read the quantity value where id equals missing.",
                             quote="Read the quantity value where id equals missing.")
        self.write_target(None, citation)
        self.assertEqual(self.run_handoff(self.adapters[0])[1]["status"], "CONTINUE")

        self.spec["equals"] = "α"
        self.items[1].update(text="Read the quantity value where id equals α.",
                             quote="Read the quantity value where id equals α.")
        self.set_source("id,quantity\r\nα,0\r\n")
        zero = self.citation("α", 2, "quantity", 2, "0", "α,0".encode())
        self.write_target(0, zero)
        self.assertEqual(self.run_handoff(self.adapters[0])[1]["status"], "COMPLETE")

    def test_duplicate_selector_and_missing_quantity_column_fail_closed(self):
        for source in ("id,quantity\nα,0\nα,0\n", "id,other\nα,0\n"):
            with self.subTest(source=source):
                self.set_source(source)
                self.write_target(0, {})
                result, report = self.run_handoff(self.adapters[0])
                self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
                self.assertEqual(report["outcomes"][0]["source_check"]["state"], "unverified")

    def test_boolean_is_not_an_integer_citation_position(self):
        self.set_source("quantity,id\r\n0,α\r\n")
        self.spec.update(column="id", value_column="quantity")
        correct = self.citation("α", 2, "quantity", 1, "0", "0,α".encode())
        for field in ("column_1_based", "source_start_line"):
            with self.subTest(field=field):
                citation = copy.deepcopy(correct)
                citation[field] = True  # JSON true compares equal to Python integer 1 without a type check.
                self.write_target(0, citation)
                result, report = self.run_handoff(self.adapters[0])
                self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
                self.assertEqual(report["outcomes"][0]["source_check"]["state"], "unverified")

    def test_expectation_rejects_downgrade_on_both_adapters(self):
        self.spec["kind"] = "csv_value"
        for field in ("publisher_url", "release", "blank_policy"):
            self.spec.pop(field)
        self.write_target(0, {})
        for program in self.adapters:
            with self.subTest(program=program):
                plain, plain_report = self.run_handoff(program, expect=False)
                self.assertEqual((plain.returncode, plain_report["status"]), (0, "COMPLETE"))
                guarded, guarded_report = self.run_handoff(program)
                self.assertEqual((guarded.returncode, guarded_report["status"]), (1, "CONTINUE"))
                self.assertEqual(guarded_report["cited_value_expectations"][0]["state"],
                                 "downgraded_source_check")
                self.assertEqual(guarded_report["outcomes"][0]["effective_status"], "runnable")

        self.row.pop("source_check")
        for program in self.adapters:
            with self.subTest(program=program, dropped=True):
                dropped, report = self.run_handoff(program)
                self.assertEqual((dropped.returncode, report["status"]), (1, "CONTINUE"))
                self.assertEqual(report["cited_value_expectations"][0]["state"], "missing_source_check")

    def test_source_and_cited_expectations_cannot_conflict(self):
        self.recapture()
        digest = hashlib.sha256(self.record.read_bytes()).hexdigest()
        for program in self.adapters:
            with self.subTest(program=program):
                command = [sys.executable, str(program), "handoff", "--record", str(self.record),
                           "--root", str(self.root), "--reviewed-record-sha256", digest,
                           "--expect-source-check", "answer", self.source, self.target,
                           "--expect-cited-value", "answer", self.source, "different.json"]
                result = subprocess.run(command, text=True, capture_output=True, timeout=10)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn("CONFLICTING_SOURCE_EXPECTATION", result.stderr)

    def test_real_hold_remains_bounded_and_independent_work_is_not_discarded(self):
        self.row.update(status="blocked", blocker="Owner paused the cited answer", restart_trigger="Owner resumes")
        other = {"id": "index", "text": "Index", "owner": "analyst", "status": "verified",
                 "acceptance": "Index saved", "evidence": "Read the index"}
        self.doc["outcomes"].append(other)
        result, report = self.run_handoff(self.adapters[0])
        self.assertEqual((result.returncode, report["status"]), (1, "BOUNDED"))
        self.assertEqual(report["cited_value_expectations"][0]["state"], "blocked")
        self.assertEqual(report["outcomes"][1]["effective_status"], "verified")

        other.update(status="runnable", next_action="Finish the independent index")
        other.pop("evidence")
        self.assertEqual(self.run_handoff(self.adapters[0])[1]["status"], "CONTINUE")

    def test_grouped_cited_rows_read_one_source_per_independent_request(self):
        second_target = "beta.json"
        second = copy.deepcopy(self.row)
        second["id"] = "beta"
        second["source_check"].update(target=second_target, equals="β", source_ref="beta-source",
                                      policy_ref="beta-measure", target_ref="beta-target")
        self.items.extend([
            self.item("beta-source", "Use published.csv as the authoritative source.", "beta"),
            self.item("beta-measure", "Read the quantity value where id equals β.", "beta"),
            self.item("beta-target", "Save the result as beta.json.", "beta"),
        ])
        beta_citation = self.citation("β", 4, "quantity", 2, "0", "β,0,0,plain".encode())
        (self.root / second_target).write_text(json.dumps({"source": self.source, "count": 0,
                                                          "citation": beta_citation}, ensure_ascii=False))
        self.doc["outcomes"].append(second)
        self.row["artifacts"] = []
        second["artifacts"] = []
        self.recapture()
        second["artifacts"] = [
            {"path": self.source, "sha256": hashlib.sha256((self.root / self.source).read_bytes()).hexdigest()},
            {"path": second_target, "sha256": hashlib.sha256((self.root / second_target).read_bytes()).hexdigest()},
        ]

        reads = []
        original = runtime._bound_source_bytes

        def traced(root, artifact):
            reads.append(artifact["path"])
            return original(root, artifact)

        runtime._bound_source_bytes = traced
        try:
            self.assertEqual(runtime.outcome_report(self.doc, self.root)["status"], "COMPLETE")
            self.assertEqual(reads.count(self.source), 1)
            self.assertEqual(runtime.outcome_report(self.doc, self.root)["status"], "COMPLETE")
            self.assertEqual(reads.count(self.source), 2)

            # The requested amount is also zero in the neighboring column. Its
            # submitted citation still names quantity, and must be corrected.
            policy = next(item for item in self.items if item["id"] == "beta-measure")
            for column in ("other", "missing"):
                policy["text"] = policy["quote"] = "Read the %s value where id equals β." % column
                second["source_check"]["value_column"] = column
                reads.clear()
                report = runtime.outcome_report(self.doc, self.root)
                first, changed = report["outcomes"]
                self.assertEqual(first["source_check"]["state"], "passed")
                self.assertEqual(changed["effective_status"], "runnable")
                self.assertEqual(reads.count(self.source), 1)
                if column == "other":
                    citation = changed["source_check"]["expected_citation"]
                    self.assertEqual((citation["column"], citation["column_1_based"]), ("other", 3))
                else:
                    self.assertIn("missing quantity column", changed["source_check"]["detail"])
        finally:
            runtime._bound_source_bytes = original

    def test_cited_spec_validation_rejects_bad_policy_url_and_extra_fields(self):
        for update in ({"blank_policy": "zero"}, {"publisher_url": "not a URL"},
                       {"publisher_url": "https://[malformed.example"}, {"extra": "target claim"}):
            with self.subTest(update=update):
                spec = copy.deepcopy(self.spec)
                spec.update(update)
                faults = runtime._validate_source_check(spec, "outcomes[0].source_check")
                self.assertTrue(faults)


if __name__ == "__main__":
    unittest.main()
