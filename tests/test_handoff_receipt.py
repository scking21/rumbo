"""Focused regression checks for outcome-scoped handoff receipts.

The same fixture is exercised through the source record CLI and the packaged
Codex commitments CLI.  These tests intentionally inspect the receipt against
the ordinary full handoff: a receipt is a projection, not a second status
calculation and not evidence that an unrelated outcome is complete.
"""

from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

from scripts.package_release import build_local


REPO = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class HandoffReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = tempfile.TemporaryDirectory(prefix="receipt package ")
        cls.addClassCleanup(cls.package.cleanup)
        folder = Path(cls.package.name)
        build_local(REPO, folder / "local.zip")
        with zipfile.ZipFile(folder / "local.zip") as archive:
            archive.extractall(folder)
        cls.programs = (
            REPO / "rumbo/scripts/record.py",
            folder / "rumbo/scripts/commitments.py",
        )

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="receipt project ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.record = self.root / ".rumbo/record.json"
        self.record.parent.mkdir()

    def run_cli(self, program, *args, input=None):
        return subprocess.run(
            [sys.executable, str(program), "handoff", "--record", str(self.record),
             "--root", str(self.root), *args],
            input=input, text=True, capture_output=True, timeout=10,
        )

    def write_record(self, outcomes, target="the handoff packet", objective="Deliver the packet"):
        self.record.write_text(json.dumps({
            "version": 1,
            "objective": {"text": objective, "quote": objective + "."},
            "target": target,
            "items": [],
            "checks": [],
            "outcomes": outcomes,
        }))

    def row(self, outcome_id, text, status, artifacts=(), **extra):
        result = {
            "id": outcome_id,
            "text": text,
            "owner": "worker",
            "acceptance": text + " is read back",
            "status": status,
        }
        if status == "verified":
            result["evidence"] = "read back the saved artifact"
        else:
            result["next_action"] = "continue the named work"
        if status == "blocked":
            result.update(blocker="owner decision is required", restart_trigger="owner records the decision")
        if artifacts:
            result["artifacts"] = [
                {"path": path, "sha256": sha}
                for path, sha in artifacts
            ]
        result.update(extra)
        return result

    def basic_fixture(self):
        current = self.root / "current.txt"
        stale = self.root / "stale.txt"
        protected = self.root / "protected.txt"
        current.write_text("current bytes\n")
        stale.write_text("new bytes\n")
        protected.write_text("original bytes\n")
        # The stale row deliberately retains the digest of the old bytes.
        stale_old = hashlib.sha256(b"old bytes\n").hexdigest()
        outcomes = [
            self.row("current", "Current result", "verified", (("current.txt", digest(current)),)),
            self.row("stale", "Stale result", "verified", (("stale.txt", stale_old),)),
            self.row("hold", "Owner decision", "blocked"),
            self.row("next", "Next result", "runnable"),
        ]
        self.write_record(outcomes)
        return protected

    def assert_receipt_matches(self, receipt, report, selected, expected_counts=None):
        self.assertTrue(receipt["full_report_available"])
        self.assertEqual(receipt["status"], report["status"])
        self.assertEqual(receipt["record_sha256"], report["record_sha256"])
        self.assertEqual(receipt["project_root"], report["project_root"])
        self.assertEqual(receipt["receipt_for"], selected)
        self.assertEqual(receipt["outcome"], next(row for row in report["outcomes"] if row["id"] == selected))
        counts = Counter(row["effective_status"] for row in report["outcomes"])
        # The envelope is stable even when one of the effective statuses has
        # no rows; consumers should not have to infer missing zeroes.
        self.assertEqual(receipt["outcome_counts"], {
            status: counts.get(status, 0)
            for status in ("runnable", "blocked", "verified")
        })
        if expected_counts is not None:
            self.assertEqual(receipt["outcome_counts"], expected_counts)

    def test_receipt_is_full_report_projection_and_rechecks_changed_files(self):
        """A selected receipt retains whole-handoff status and current observations."""
        protected = self.basic_fixture()
        for program in self.programs:
            common = ("--expect-unchanged", "current", "protected.txt", digest(protected))
            regular_result = self.run_cli(program, *common)
            receipt_result = self.run_cli(program, *common, "--receipt-for", "stale")
            self.assertEqual(regular_result.returncode, 1, regular_result.stderr + regular_result.stdout)
            self.assertEqual(receipt_result.returncode, 1, receipt_result.stderr + receipt_result.stdout)
            report = json.loads(regular_result.stdout)
            receipt = json.loads(receipt_result.stdout)
            self.assert_receipt_matches(
                receipt, report, "stale",
                {"runnable": 2, "blocked": 1, "verified": 1},
            )
            self.assertEqual(receipt["unchanged_expectations"],
                             [item for item in report["unchanged_expectations"] if item["outcome"] == "stale"])
            self.assertEqual(receipt["outcome"]["effective_status"], "runnable")
            self.assertEqual(receipt["outcome"]["artifacts"][0]["state"], "stale")

            # Re-observe after a protected original changes.  The selected row
            # and the whole status must change in the same way as a full report.
            protected.write_text("edited bytes\n")
            regular_result = self.run_cli(program, *common)
            receipt_result = self.run_cli(program, *common, "--receipt-for", "current")
            report = json.loads(regular_result.stdout)
            receipt = json.loads(receipt_result.stdout)
            self.assert_receipt_matches(receipt, report, "current")
            self.assertEqual(receipt["outcome"]["effective_status"], "runnable")
            self.assertEqual(receipt["unchanged_expectations"],
                             [item for item in report["unchanged_expectations"] if item["outcome"] == "current"])
            protected.write_text("original bytes\n")

    def test_missing_or_blank_receipt_id_is_explicit_error_even_when_complete(self):
        artifact = self.root / "done.txt"
        artifact.write_text("done\n")
        self.write_record([self.row("done", "Done", "verified", (("done.txt", digest(artifact)),))])
        for program in self.programs:
            regular = self.run_cli(program)
            self.assertEqual((regular.returncode, json.loads(regular.stdout)["status"]), (0, "COMPLETE"))
            for selected in ("missing", "", "   "):
                result = self.run_cli(program, "--receipt-for", selected)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertRegex(result.stderr, r"(?i)(receipt|outcome).*(unknown|missing|nonempty|invalid)")
                if result.stdout:
                    self.assertIsNone(json.loads(result.stdout).get("outcome"))

    def cited_fixture(self):
        source = self.root / "published.csv"
        target = self.root / "answer.json"
        source.write_text("id,quantity\nα,7\nβ,2\n")
        source_sha = digest(source)
        raw_row = "α,7".encode()
        citation = {
            "artifact": "published.csv",
            "source_sha256": source_sha,
            "publisher_url": "https://data.example.edu/releases/current.csv",
            "release": "2026-final",
            "source_start_line": 2,
            "row_selector": {"column": "id", "equals": "α"},
            "column": "quantity",
            "column_1_based": 2,
            "raw_value": "7",
            "row_sha256": hashlib.sha256(raw_row).hexdigest(),
        }
        target.write_text(json.dumps({"source": "published.csv", "citation": citation, "count": 7}))
        spec = {
            "kind": "csv_cited_value", "source": "published.csv", "target": "answer.json",
            "source_ref": "source", "target_ref": "target", "policy_ref": "measure",
            "column": "id", "equals": "α", "value_column": "quantity", "count_field": "count",
            "publisher_url": citation["publisher_url"], "release": "2026-final", "blank_policy": "reject",
        }
        items = [
            {"id": "source", "text": "Use published.csv as the authoritative source.",
             "quote": "Use published.csv as the authoritative source.", "scope": "cited", "status": "authorized"},
            {"id": "measure", "text": "Read the quantity value where id equals α.",
             "quote": "Read the quantity value where id equals α.", "scope": "cited", "status": "authorized"},
            {"id": "target", "text": "Save the result as answer.json.",
             "quote": "Save the result as answer.json.", "scope": "cited", "status": "authorized"},
        ]
        self.write_record([
            self.row("cited", "Cited answer", "verified",
                     (("published.csv", source_sha), ("answer.json", digest(target))),
                     source_check=spec),
            self.row("unrelated", "Unrelated work", "runnable"),
            ], target="the cited answer")
        record = json.loads(self.record.read_text())
        record["items"] = items
        self.record.write_text(json.dumps(record, ensure_ascii=False))
        receipt = dict(outcome="cited", source="published.csv", target="answer.json",
                       column="id", equals="α", value_column="quantity", count_field="count",
                       source_sha256=source_sha, publisher_url=citation["publisher_url"],
                       release="2026-final", blank_policy="reject")
        return receipt

    def test_cited_matches_remains_observation_and_does_not_hide_unrelated_work(self):
        receipt = self.cited_fixture()
        for program in self.programs:
            args = ("--expect-cited-value", json.dumps(receipt, ensure_ascii=False),
                    "--observe-cited-artifact", "cited")
            regular_result = self.run_cli(program, *args)
            receipt_result = self.run_cli(program, *args, "--receipt-for", "cited")
            self.assertEqual(regular_result.returncode, 1, regular_result.stderr + regular_result.stdout)
            self.assertEqual(receipt_result.returncode, 1, receipt_result.stderr + receipt_result.stdout)
            report = json.loads(regular_result.stdout)
            selected = json.loads(receipt_result.stdout)
            self.assert_receipt_matches(selected, report, "cited")
            self.assertEqual(report["status"], "CONTINUE")
            self.assertEqual(report["cited_artifact_observation"]["state"], "matches")
            self.assertEqual(selected["cited_artifact_observation"], report["cited_artifact_observation"])
            self.assertEqual(selected["cited_value_expectations"],
                             [item for item in report["cited_value_expectations"] if item["outcome"] == "cited"])
            self.assertEqual(selected["outcome"]["effective_status"], "verified")

    def test_stream_failure_record_change_and_success_keep_envelopes(self):
        artifact = self.root / "done.txt"
        artifact.write_text("done\n")
        self.write_record([self.row("done", "Done", "verified", (("done.txt", digest(artifact)),))])
        old_digest = digest(self.record)
        for program in self.programs:
            command = [sys.executable, str(program), "handoff", "--record", str(self.record),
                       "--root", str(self.root), "--stream", "--receipt-for", "done"]
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, bufsize=1)
            try:
                process.stdin.write("bad-digest\n")
                process.stdin.flush()
                first = json.loads(process.stdout.readline())
                self.assertEqual((first["sequence"], first["exit_code"]), (1, 2))
                self.assertIn("INVALID_REVIEW_DIGEST", first["errors"][0])

                # A changed reviewed record is a distinct failure; do not
                # silently turn it into the old receipt while the stream lives.
                current = json.loads(self.record.read_text())
                current["target"] = "the renamed handoff packet"
                self.record.write_text(json.dumps(current))
                new_digest = digest(self.record)
                process.stdin.write(old_digest + "\n")
                process.stdin.flush()
                second = json.loads(process.stdout.readline())
                self.assertEqual((second["sequence"], second["exit_code"]), (2, 2))
                self.assertIn("HANDOFF_RECORD_CHANGED", second["errors"][0])

                process.stdin.write(new_digest + "\n")
                process.stdin.flush()
                third = json.loads(process.stdout.readline())
                self.assertEqual((third["sequence"], third["exit_code"]), (3, 0))
                receipt = third["report"]
                full_result = self.run_cli(program)
                self.assertEqual(full_result.returncode, 0, full_result.stderr + full_result.stdout)
                full_report = json.loads(full_result.stdout)
                self.assert_receipt_matches(receipt, full_report, "done",
                                             {"verified": 1, "runnable": 0, "blocked": 0})
            finally:
                process.stdin.close()
                process.wait(timeout=10)
                if process.poll() is None:
                    process.kill()
                process.stdout.close()
                process.stderr.close()
            self.assertEqual(process.returncode, 2)


if __name__ == "__main__":
    unittest.main()
