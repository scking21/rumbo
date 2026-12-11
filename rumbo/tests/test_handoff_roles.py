"""The conservative budget option must survive every handoff projection."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
SPEC = importlib.util.spec_from_file_location("handoff_record", SCRIPT)
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)


class HandoffRolesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / ".rumbo" / "record.json"
        self.path.parent.mkdir()
        self.row = dict(id="plan", text="Plan", owner="editor", status="verified",
                        acceptance="Budget fits", evidence="Checked", required_checks=["price"])
        self.check = dict(id="price", kind="within_budget", amounts=[dict(unit=10, quantity=2), 5],
                          total_cap=100)
        self.doc = dict(version=1, objective=dict(text="Book", quote="$10, $5, 2 tickets and $100."),
                        target="Itinerary", outcomes=[self.row], checks=[self.check], items=[])
        self.save()

    def save(self):
        self.raw = json.dumps(self.doc).encode()
        self.digest = hashlib.sha256(self.raw).hexdigest()
        self.path.write_bytes(self.raw)

    def handoff(self, *options, stdin=""):
        return subprocess.run([sys.executable, "-I", "-S", SCRIPT, "handoff", "--record",
                               self.path, "--root", self.root, *options], input=stdin,
                              text=True, capture_output=True, timeout=10)

    def test_opt_in_reopens_only_the_bound_outcome_and_keeps_receipt_status(self):
        independent = dict(self.row, id="guide")
        del independent["required_checks"]
        self.doc["outcomes"].append(independent)
        self.save()
        plain = self.handoff()
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertEqual(json.loads(plain.stdout)["status"], "COMPLETE")
        opts = ["--review-roles", "--reviewed-record-sha256", self.digest]
        strict = self.handoff(*opts)
        self.assertEqual(strict.returncode, 1, strict.stderr)
        report = json.loads(strict.stdout)
        self.assertEqual(report["status"], "CONTINUE")
        row, other = report["outcomes"]
        self.assertEqual((row["recorded_status"], row["effective_status"]), ("verified", "runnable"))
        self.assertEqual(other["effective_status"], "verified")
        check, = row["required_checks"]
        self.assertEqual(check["state"], "review")
        for field in ("amounts[0].unit", "amounts[1]", "total_cap"):
            self.assertIn(field, check["detail"])
        self.assertIn("explain --review-roles", row["next_action"])
        for selected in (row, other):
            compact = self.handoff(*opts, "--receipt-for", selected["id"])
            self.assertEqual(compact.returncode, 1, compact.stderr)
            receipt = json.loads(compact.stdout)
            self.assertEqual((receipt["status"], receipt["outcome"]), ("CONTINUE", selected))
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_stream_cache_separates_modes_and_invalidates_on_changed_bytes(self):
        self.doc["outcomes"].extend(dict(self.row, id=str(i)) for i in range(30))
        self.save()
        cache = {}
        with patch.object(reader, "_explain_budget", wraps=reader._explain_budget) as explain:
            for strict in (False, True, True, False, True):
                result = reader._handoff_result(self.path, self.root, self.digest,
                                                cache=cache, review_roles=strict)
                self.assertEqual(result["exit_code"], int(strict))
                self.assertEqual({row["effective_status"] for row in result["report"]["outcomes"]},
                                 {"runnable" if strict else "verified"})
            self.assertEqual(explain.call_count, 1)
            old = self.digest
            self.doc["objective"]["quote"] = "Tickets cost $10 each for 2. Fee $5. Total budget $100."
            self.save()
            changed = reader._handoff_result(self.path, self.root, old, cache=cache, review_roles=True)
            self.assertIn("HANDOFF_RECORD_CHANGED", changed["errors"][0])
            fresh = reader._handoff_result(self.path, self.root, self.digest, cache=cache, review_roles=True)
            self.assertEqual(fresh["exit_code"], 0, fresh)
            self.assertEqual(explain.call_count, 2)

    def test_required_active_clean_budgets_only(self):
        self.doc["checks"].extend([
            dict(self.check, id="failed", amounts=[100], total_cap=10),
            dict(self.check, id="unsupported", amounts=[8]),
            dict(self.check, id="spare", replaces=["price"]),
            dict(id="window", kind="fits_window", start="09:00", end="10:00", segments_min=[30]),
        ])
        self.doc["objective"]["quote"] += " From 09:00 to 10:00 for 30 minutes."
        self.row["required_checks"] += ["failed", "unsupported", "window", "absent"]
        self.assertEqual(reader.validate_record(self.doc), [])
        plain = reader.outcome_report(self.doc, self.root)
        with patch.object(reader, "_explain_budget", side_effect=AssertionError):
            strict = reader.outcome_report(self.doc, self.root, review_roles=True)
        self.assertEqual(strict, plain)
        checks = strict["outcomes"][0]["required_checks"]
        self.assertEqual([item["state"] for item in checks],
                         ["retired", "failed", "unsourced", "passed", "missing"])

    def test_strict_mode_uses_one_quote_index_and_refuses_unqualified_results(self):
        self.doc["checks"] = [dict(self.check, id=str(i)) for i in range(30)]
        self.row["required_checks"] = [check["id"] for check in self.doc["checks"]]
        checks = reader._required_check_results(self.doc, self.doc["outcomes"])
        self.assertEqual({check["state"] for check in checks.values()}, {"passed"})
        previous = reader._READING
        with patch.object(reader, "_active_quotes", wraps=reader._active_quotes) as index:
            report = reader.outcome_report(self.doc, self.root, checks=checks, review_roles=True)
        self.assertIs(reader._READING, previous)
        self.assertEqual(index.call_count, 1)
        self.assertEqual(report["status"], "CONTINUE")
        self.assertEqual({check["state"] for check in checks.values()}, {"passed"})

    def test_reviewed_edition_stream_retains_required_budget_review(self):
        edition = dict(outcome="plan", source="data.csv", target="answer.json", column="id",
                       equals="a", value_column="cost", count_field="count", source_sha256="a" * 64,
                       publisher_url="https://example.org/data.csv", release="v1", blank_policy="reject")
        request = json.dumps(dict(reviewed_record_sha256=self.digest, receipt=edition))
        result = self.handoff("--stream-cited-value", "plan", "--review-roles",
                              "--receipt-for", "plan", stdin=request + "\n" + request)
        self.assertEqual(result.returncode, 1, result.stderr)
        rows = [json.loads(line)["report"] for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["outcome"]["required_checks"][0]["state"], "review")
            self.assertEqual(row["cited_value_expectations"][0]["state"], "missing_source_check")
        self.assertEqual(self.path.read_bytes(), self.raw)
