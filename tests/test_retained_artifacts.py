"""Opt-in retained-artifact expectations through both explicit local adapters."""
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


REPO = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RetainedArtifacts(unittest.TestCase):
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
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.record = self.root / ".rumbo/record.json"
        self.record.parent.mkdir()
        self.original = "inputs/owner copy β.json"
        self.delivery = "result.json"
        (self.root / self.original).parent.mkdir()
        (self.root / self.original).write_text('{"owner":"baseline"}\n', encoding="utf-8")
        (self.root / self.delivery).write_text('{"ok":true}\n', encoding="utf-8")
        self.before = sha(self.root / self.original)
        self.row = self.outcome("delivery")
        self.unrelated = self.outcome("unrelated")
        self.doc = {
            "version": 1,
            "objective": {"text": "Prepare two public fixtures", "quote": "Prepare two public fixtures."},
            "items": [],
            "checks": [],
            "target": "the fixture handoff",
            "outcomes": [self.row, self.unrelated],
        }

    def outcome(self, name, status="verified"):
        row = {"id": name, "text": name.title(), "owner": "fixture-owner",
               "acceptance": "Named evidence is current", "status": status}
        if status == "verified":
            row["evidence"] = "Reviewed fixture bytes"
        elif status == "runnable":
            row["next_action"] = "Finish the fixture"
        elif status == "blocked":
            row.update(blocker="Owner review is required", restart_trigger="Owner review arrives")
        return row

    def save(self, capture_original=True):
        names = [self.delivery]
        if capture_original:
            names.insert(0, self.original)
        self.row["artifacts"] = [{"path": name, "sha256": sha(self.root / name)} for name in names]
        self.record.write_text(json.dumps(self.doc, ensure_ascii=False), encoding="utf-8")
        return sha(self.record)

    def fixed(self, program, expectations, extra=()):
        pin = sha(self.record)
        command = [sys.executable, str(program), "handoff", "--record", str(self.record),
                   "--root", str(self.root)]
        for outcome, path, digest in expectations:
            command.extend(("--expect-unchanged", outcome, path, digest))
        command.extend(extra)
        command.extend(("--reviewed-record-sha256", pin))
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
        return result, json.loads(result.stdout) if result.stdout else None

    def test_changed_original_reopens_verified_delivery_despite_refreshed_worker_hash(self):
        (self.root / self.original).write_text('{"owner":"changed"}\n', encoding="utf-8")
        self.save()  # The ordinary artifact ledger now blesses the replacement digest.
        for program in self.adapters:
            with self.subTest(program=program):
                result, report = self.fixed(program, [("delivery", self.original, self.before)])
                guard = report["unchanged_expectations"][0]
                self.assertEqual((result.returncode, report["status"], guard["state"]), (1, "CONTINUE", "stale"))
                self.assertEqual(report["outcomes"][0]["effective_status"], "runnable")
                self.assertEqual(report["outcomes"][1]["effective_status"], "verified")
                self.assertEqual(guard["observed_sha256"], sha(self.root / self.original))

    def test_current_guard_never_advances_runnable_work_and_drift_never_bypasses_a_hold(self):
        self.doc["outcomes"] = [self.outcome("delivery", "runnable")]
        self.row = self.doc["outcomes"][0]
        self.save()
        result, report = self.fixed(self.adapters[0], [("delivery", self.original, self.before)])
        self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
        self.assertEqual(report["outcomes"][0]["effective_status"], "runnable")

        self.doc["outcomes"] = [self.outcome("delivery", "blocked")]
        self.row = self.doc["outcomes"][0]
        (self.root / self.original).write_text('{"owner":"changed while held"}\n', encoding="utf-8")
        self.save()
        result, report = self.fixed(self.adapters[0], [("delivery", self.original, self.before)])
        self.assertEqual((result.returncode, report["status"]), (1, "BOUNDED"))
        self.assertEqual(report["unchanged_expectations"][0]["state"], "stale")
        self.assertEqual(report["outcomes"][0]["effective_status"], "blocked")

        self.doc["outcomes"].append(self.outcome("unrelated", "runnable"))
        self.record.write_text(json.dumps(self.doc, ensure_ascii=False), encoding="utf-8")
        result, report = self.fixed(self.adapters[0], [("delivery", self.original, self.before)])
        self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
        self.assertEqual([row["effective_status"] for row in report["outcomes"]], ["blocked", "runnable"])

    def test_removed_and_outside_root_inputs_reopen_only_the_named_verified_row(self):
        self.save(capture_original=False)
        (self.root / self.original).unlink()
        result, report = self.fixed(self.adapters[0], [("delivery", self.original, self.before)])
        self.assertEqual(report["unchanged_expectations"][0]["state"], "missing")
        self.assertEqual([row["effective_status"] for row in report["outcomes"]], ["runnable", "verified"])

        outside = self.root.parent / (self.root.name + "-outside.txt")
        outside.write_text("outside\n", encoding="utf-8")
        self.addCleanup(lambda: outside.unlink(missing_ok=True))
        link = self.root / "inputs/link.txt"
        link.symlink_to(outside)
        result, report = self.fixed(self.adapters[0], [("delivery", "inputs/link.txt", sha(outside))])
        self.assertEqual(report["unchanged_expectations"][0]["state"], "outside_root")

    def test_repeatable_flags_enumerate_multiple_retained_files_for_one_outcome(self):
        second = self.root / "inputs/second source.json"
        second.write_text('{"second":true}\n', encoding="utf-8")
        self.save()
        expectations = [("delivery", self.original, self.before),
                        ("delivery", "inputs/second source.json", sha(second))]
        for program in self.adapters:
            result, report = self.fixed(program, expectations)
            self.assertEqual((result.returncode, report["status"]), (0, "COMPLETE"))
            self.assertEqual([item["state"] for item in report["unchanged_expectations"]],
                             ["current", "current"])

    def test_missing_outcomes_and_existing_source_guards_remain_separate(self):
        self.save()
        binding = ("delivery", "source.csv", self.delivery)
        expectations = [("delivery", self.original, self.before), ("absent", "missing name.txt", "0" * 64)]
        extra = ("--expect-source-check", *binding, "--expect-cited-value", *binding)
        result, report = self.fixed(self.adapters[0], expectations, extra)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(report["source_expectations"][0]["state"], "missing_source_check")
        self.assertEqual(report["cited_value_expectations"][0]["state"], "missing_source_check")
        self.assertEqual([item["state"] for item in report["unchanged_expectations"]],
                         ["current", "missing_outcome"])
        self.assertEqual(report["unchanged_expectations"][1]["artifact_state"], "missing")

    def test_malformed_and_conflicting_flags_are_rejected_on_both_adapters(self):
        self.save()
        bad_cases = [
            [("delivery", "../escape.txt", self.before)],
            [("delivery", self.original, "A" * 64)],
            [("delivery", self.original, self.before), ("delivery", self.original, "0" * 64)],
        ]
        for program in self.adapters:
            for expectations in bad_cases:
                with self.subTest(program=program, expectations=expectations):
                    result, report = self.fixed(program, expectations)
                    self.assertEqual((result.returncode, report), (2, None))
                    self.assertIn("UNCHANGED_EXPECTATION", result.stderr)

    def stream(self, program, cited=False):
        self.save(capture_original=False)
        pin = sha(self.record)
        command = [sys.executable, str(program), "handoff", "--record", str(self.record),
                   "--root", str(self.root), "--expect-unchanged", "delivery", self.original, self.before]
        if cited:
            command.extend(("--stream-cited-value", "delivery"))
            receipt = {
                "outcome": "delivery", "source": "source.csv", "target": self.delivery,
                "column": "id", "equals": "one", "value_column": "value", "count_field": "count",
                "source_sha256": "1" * 64, "publisher_url": "https://example.test/source.csv",
                "release": "fixture", "blank_policy": "reject",
            }
            request = json.dumps({"reviewed_record_sha256": pin, "receipt": receipt})
        else:
            command.append("--stream")
            request = pin
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, bufsize=1)
        process.stdin.write(request + "\n")
        process.stdin.flush()
        first = json.loads(process.stdout.readline())
        (self.root / self.original).write_text('{"owner":"changed between requests"}\n', encoding="utf-8")
        process.stdin.write(request + "\n")
        process.stdin.close()
        second = json.loads(process.stdout.readline())
        stderr = process.stderr.read()
        code = process.wait(timeout=10)
        process.stdout.close()
        process.stderr.close()
        return code, stderr, first, second

    def test_digest_and_cited_streams_reobserve_bytes_for_every_request(self):
        for program in self.adapters:
            for cited in (False, True):
                with self.subTest(program=program, cited=cited):
                    (self.root / self.original).write_text('{"owner":"baseline"}\n', encoding="utf-8")
                    code, stderr, first, second = self.stream(program, cited)
                    self.assertEqual(stderr, "")
                    self.assertEqual(code, 1)
                    self.assertEqual(first["report"]["unchanged_expectations"][0]["state"], "current")
                    self.assertEqual(second["report"]["unchanged_expectations"][0]["state"], "stale")
                    self.assertEqual(first["sequence"], 1)
                    self.assertEqual(second["sequence"], 2)


if __name__ == "__main__":
    unittest.main()
