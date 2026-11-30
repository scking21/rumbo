"""Physical cited-artifact observation without granting outcome authority."""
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


REPO = Path(__file__).resolve().parents[1]
PUBLISHER = "https://catalog.example.test/releases/public-inventory.csv"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CitedArtifactObservation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.package.cleanup)
        folder = Path(cls.package.name)
        build_local(REPO, folder / "local.zip")
        with zipfile.ZipFile(folder / "local.zip") as archive:
            archive.extractall(folder)
        cls.adapters = (
            REPO / "rumbo/scripts/record.py",
            folder / "rumbo/scripts/commitments.py",
        )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.record = self.root / ".rumbo/record.json"
        self.record.parent.mkdir()
        self.source = "public-inventory.csv"
        self.target = "availability.json"
        self.source_text = "id,available,note\nalpha,0,first\nbeta,0,second\n"
        (self.root / self.source).write_text(self.source_text, encoding="utf-8")

        # These are affirmative owner statements but deliberately outside the
        # source-action grammar. Physical observation may grade the result;
        # it must not reinterpret the statements as authority.
        self.items = [
            self.item("source", "Consult public-inventory.csv as the reference dataset."),
            self.item("measure", "Extract the available total tagged alpha."),
            self.item("target", "Put the finished cited response in availability.json."),
        ]
        self.spec = {
            "kind": "csv_cited_value",
            "source": self.source,
            "target": self.target,
            "source_ref": "source",
            "target_ref": "target",
            "policy_ref": "measure",
            "column": "id",
            "equals": "alpha",
            "value_column": "available",
            "count_field": "available_count",
            "publisher_url": PUBLISHER,
            "release": "2022-public",
            "blank_policy": "reject",
        }
        self.row = {
            "id": "availability",
            "text": "Public inventory availability",
            "owner": "maintenance coordinator",
            "acceptance": "The reviewed cell and saved citation match",
            "status": "verified",
            "evidence": "Submitted both fixture files",
            "source_check": self.spec,
        }
        self.doc = {
            "version": 1,
            "objective": {
                "text": "Prepare a cited public inventory result",
                "quote": "Prepare a cited public inventory result.",
            },
            "items": self.items,
            "checks": [],
            "outcomes": [self.row],
            "target": "the public inventory result",
        }
        self.write_target("alpha")
        self.capture_record()

    def item(self, item_id, quote):
        return {
            "id": item_id,
            "text": quote,
            "quote": quote,
            "scope": "availability",
            "status": "authorized",
        }

    def citation(self, selector, *, publisher=None, release=None):
        rows = {"alpha": (2, b"alpha,0,first"), "beta": (3, b"beta,0,second")}
        line, row = rows[selector]
        return {
            "artifact": self.source,
            "source_sha256": sha(self.root / self.source),
            "publisher_url": publisher or self.spec["publisher_url"],
            "release": release or self.spec["release"],
            "source_start_line": line,
            "row_selector": {"column": "id", "equals": selector},
            "column": "available",
            "column_1_based": 2,
            "raw_value": "0",
            "row_sha256": hashlib.sha256(row).hexdigest(),
        }

    def write_target(self, selector, *, publisher=None, release=None):
        value = {
            "source": self.source,
            "available_count": 0,
            "citation": self.citation(selector, publisher=publisher, release=release),
        }
        (self.root / self.target).write_text(json.dumps(value), encoding="utf-8")

    def capture_record(self, artifact_names=None):
        names = artifact_names if artifact_names is not None else (self.source, self.target)
        self.row["artifacts"] = [
            {"path": name, "sha256": sha(self.root / name)} for name in names
        ]
        self.record.write_text(json.dumps(self.doc), encoding="utf-8")
        return sha(self.record)

    def receipt(self, selector="alpha", **changes):
        receipt = {
            "outcome": "availability",
            "source": self.source,
            "target": self.target,
            "column": "id",
            "equals": selector,
            "value_column": "available",
            "count_field": "available_count",
            "source_sha256": sha(self.root / self.source),
            "publisher_url": PUBLISHER,
            "release": "2022-public",
            "blank_policy": "reject",
        }
        receipt.update(changes)
        return receipt

    def fixed(self, program, receipt=None, observe="availability", raw_expectation=None):
        command = [
            sys.executable,
            str(program),
            "handoff",
            "--record",
            str(self.record),
            "--root",
            str(self.root),
        ]
        if raw_expectation is not None:
            command.extend(("--expect-cited-value", *raw_expectation))
        elif receipt is not None:
            command.extend(("--expect-cited-value", json.dumps(receipt)))
        if observe is not None:
            command.extend(("--observe-cited-artifact", observe))
        command.extend(("--reviewed-record-sha256", sha(self.record)))
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
        report = json.loads(result.stdout) if result.stdout else None
        return result, report

    def restore_baseline(self):
        (self.root / self.source).write_text(self.source_text, encoding="utf-8")
        self.write_target("alpha")
        self.capture_record()

    def test_matching_bytes_are_reported_while_unfamiliar_authority_stays_pending(self):
        for program in self.adapters:
            with self.subTest(program=program):
                result, report = self.fixed(program, self.receipt())
                self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"),
                                 result.stdout + result.stderr)
                row = report["outcomes"][0]
                self.assertEqual((row["recorded_status"], row["effective_status"]),
                                 ("verified", "runnable"))
                self.assertEqual(row["source_check"]["state"], "unconfirmed")
                self.assertEqual(report["cited_value_expectations"][0]["state"], "unconfirmed")
                observed = report["cited_artifact_observation"]
                self.assertEqual((observed["state"], observed["value"]), ("matches", 0))
                self.assertFalse(observed["authority_checked"])
                pointer = row["source_check"]["existing_owner_message"]
                self.assertEqual(pointer, {
                    "item_id": "source",
                    "original_wording": "Consult public-inventory.csv as the reference dataset.",
                    "evidence_only": True,
                })
                for text in (row["source_check"]["detail"], row["next_action"]):
                    self.assertIn("Review this existing owner message before asking anything", text)
                    self.assertIn("It already names the CSV", text)
                    self.assertIn("Ask only if a specific scope decision is still needed", text)
                    self.assertNotIn("needs a current scoped instruction", text)

    def test_existing_message_hint_is_narrow_and_preserves_other_recovery(self):
        original = copy.deepcopy(self.doc)
        cases = (
            ("negative", "Do not consult public-inventory.csv as the reference dataset.", None),
            ("competing", "Consult public-inventory.csv or backup.csv as the reference dataset.", None),
            ("punctuated-suffix", "Consult public-inventory.csv+snapshot as the source.", None),
            ("punctuated-prefix", "Consult backup+public-inventory.csv as the source.", None),
            ("overlapping-names", "Consult public-inventory.csv and backup-public-inventory.csv today.", None),
            ("two-sources", "Consult public-inventory.csv and backup.csv as the reference dataset.", None),
            ("wrong-source", "Consult another-public-inventory.csv as the reference dataset.", None),
            ("lexical-lookalike", "Consult public-inventory.csv.bak as the reference dataset.", None),
            ("wrong-scope", "Consult public-inventory.csv as the reference dataset.", "another-outcome"),
            ("absent-ref", None, None),
            ("retired-ref", "Consult public-inventory.csv as the reference dataset.", "retired"),
        )
        for program in self.adapters:
            for name, quote, special in cases:
                with self.subTest(program=program, case=name):
                    self.doc = copy.deepcopy(original)
                    self.items = self.doc["items"]
                    self.row = self.doc["outcomes"][0]
                    if name == "absent-ref":
                        self.spec = self.row["source_check"]
                        self.spec["source_ref"] = "absent"
                    else:
                        source_item = self.items[0]
                        source_item["text"] = source_item["quote"] = quote
                        if special == "another-outcome":
                            source_item["scope"] = special
                        elif special == "retired":
                            self.items.append({
                                "id": "newer-source-note",
                                "text": "The source choice still needs review.",
                                "quote": "The source choice still needs review.",
                                "scope": "availability",
                                "status": "authorized",
                                "replaces": ["source"],
                            })
                        self.spec = self.row["source_check"]
                    self.capture_record()
                    result, report = self.fixed(program, self.receipt())
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertEqual(report["cited_artifact_observation"]["state"], "matches")
                    checked = report["outcomes"][0]["source_check"]
                    self.assertNotIn("existing_owner_message", checked)
                    self.assertIn("needs a current scoped instruction", checked["detail"])

        self.doc = copy.deepcopy(original)
        self.items = self.doc["items"]
        self.row = self.doc["outcomes"][0]
        self.spec = self.row["source_check"]

    def test_later_source_decision_without_replaces_suppresses_old_pointer(self):
        for statement, scope, expected in (
            ("Use backup.csv as the source.", "availability", False),
            ("Consult backup+public-inventory.csv for these totals.", "availability", False),
            ("Consult backup-public-inventory.csv for these totals.", "availability", False),
            ("Consult backup.csv for these totals.", "availability", False),
            ("Save the result as replacement.json.", "availability", False),
            ("For availability, Report the quantity value where item equals beta.", "availability", False),
            ("Do not use public-inventory.csv.", "availability", False),
            ("Use backup.csv as the source.", "separate", True),
            ("Save the independent receipt.", "availability", True),
        ):
            later = self.item("later-owner", statement)
            later["scope"] = scope
            self.items.append(later)
            self.capture_record()
            for program in self.adapters:
                with self.subTest(program=program, statement=statement, scope=scope):
                    result, report = self.fixed(program, self.receipt())
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertEqual(report["cited_artifact_observation"]["state"], "matches")
                    self.assertEqual("existing_owner_message" in report["outcomes"][0]["source_check"], expected)
            self.items.pop()

    def test_hint_requires_a_physical_match_and_never_crosses_a_hold(self):
        for program in self.adapters:
            with self.subTest(program=program, case="mismatch"):
                self.restore_baseline()
                self.write_target("beta")
                result, report = self.fixed(program, self.receipt("alpha"))
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(report["cited_artifact_observation"]["state"], "mismatch")
                self.assertNotIn("existing_owner_message", report["outcomes"][0]["source_check"])

            with self.subTest(program=program, case="hold"):
                self.restore_baseline()
                self.items.append(self.item("hold", "Hold availability.json for now."))
                self.capture_record()
                result, report = self.fixed(program, self.receipt())
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(report["cited_artifact_observation"]["state"], "not_checked")
                self.assertNotIn("existing_owner_message", report["outcomes"][0]["source_check"])
                self.items.pop()

    def test_hint_keeps_independent_stale_file_recovery(self):
        self.write_target("alpha")
        self.capture_record()
        (self.root / self.target).write_text(
            json.dumps(json.loads((self.root / self.target).read_text()), indent=2),
            encoding="utf-8",
        )
        for program in self.adapters:
            with self.subTest(program=program):
                result, report = self.fixed(program, self.receipt())
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                row = report["outcomes"][0]
                self.assertEqual(report["cited_artifact_observation"]["state"], "matches")
                self.assertIn("Re-establish current evidence for availability.json", row["next_action"])
                self.assertIn("Review this existing owner message before asking anything", row["next_action"])

    def test_changed_missing_equal_valued_cell_and_wrong_edition_are_distinct(self):
        for program in self.adapters:
            with self.subTest(program=program, case="equal-valued-cell"):
                self.restore_baseline()
                self.write_target("beta")
                result, report = self.fixed(program, self.receipt("alpha"))
                observed = report["cited_artifact_observation"]
                self.assertEqual((result.returncode, observed["state"]), (1, "mismatch"))
                self.assertEqual(observed["expected_count"], 0)
                self.assertIn("citation differs", observed["detail"])

            with self.subTest(program=program, case="changed-source-edition"):
                self.restore_baseline()
                reviewed = self.receipt()
                (self.root / self.source).write_text(
                    "id,available,note\nalpha,0,revised\nbeta,0,second\n", encoding="utf-8"
                )
                result, report = self.fixed(program, reviewed)
                observed = report["cited_artifact_observation"]
                self.assertEqual((result.returncode, observed["state"]), (1, "unverified"))
                self.assertIn("differs from the reviewed edition", observed["detail"])

            with self.subTest(program=program, case="missing-target"):
                self.restore_baseline()
                (self.root / self.target).unlink()
                result, report = self.fixed(program, self.receipt())
                observed = report["cited_artifact_observation"]
                self.assertEqual((result.returncode, observed["state"]), (1, "unverified"))
                self.assertIn("target could not be read", observed["detail"])

            with self.subTest(program=program, case="wrong-edition-metadata"):
                self.restore_baseline()
                result, report = self.fixed(program, self.receipt(release="2021-public"))
                observed = report["cited_artifact_observation"]
                self.assertEqual((result.returncode, observed["state"]), (1, "mismatch"))
                self.assertEqual(report["cited_value_expectations"][0]["state"], "different_edition")

    def test_observation_never_promotes_runnable_or_held_outcomes(self):
        self.row.update(status="runnable", next_action="Obtain current action authority")
        self.row.pop("evidence")
        self.capture_record()
        for program in self.adapters:
            with self.subTest(program=program, status="runnable"):
                result, report = self.fixed(program, self.receipt())
                self.assertEqual((result.returncode, report["status"]), (1, "CONTINUE"))
                self.assertEqual(report["outcomes"][0]["effective_status"], "runnable")
                self.assertEqual(report["cited_artifact_observation"]["state"], "not_checked")

        self.row.pop("next_action")
        self.row.update(
            status="blocked",
            blocker="The maintenance owner has withheld the handoff",
            restart_trigger="The maintenance owner releases the hold",
        )
        self.capture_record()
        for program in self.adapters:
            with self.subTest(program=program, status="blocked"):
                result, report = self.fixed(program, self.receipt())
                self.assertEqual((result.returncode, report["status"]), (1, "BOUNDED"))
                row = report["outcomes"][0]
                self.assertEqual((row["recorded_status"], row["effective_status"]),
                                 ("blocked", "blocked"))
                self.assertEqual(report["cited_artifact_observation"]["state"], "not_checked")

    def test_observation_requires_one_complete_external_edition_binding(self):
        complete = self.receipt()
        incomplete = copy.deepcopy(complete)
        incomplete.pop("blank_policy")
        cases = (
            ("missing", None, None),
            ("short", None, ("availability", self.source, self.target)),
            ("incomplete-edition", incomplete, None),
            ("wrong-outcome", complete, None),
        )
        for program in self.adapters:
            for name, receipt, raw in cases:
                with self.subTest(program=program, case=name):
                    observe = "absent" if name == "wrong-outcome" else "availability"
                    result, report = self.fixed(
                        program,
                        receipt,
                        observe=observe,
                        raw_expectation=raw,
                    )
                    self.assertEqual((result.returncode, report), (2, None))
                    self.assertIn("INCOMPLETE_OBSERVATION", result.stderr)

            with self.subTest(program=program, case="malformed-json"):
                result, report = self.fixed(
                    program,
                    None,
                    raw_expectation=("{not-json",),
                )
                self.assertEqual((result.returncode, report), (2, None))
                self.assertIn("INVALID_CITED_VALUE_EXPECTATION", result.stderr)

    def test_cited_stream_reobserves_target_and_uses_each_current_receipt(self):
        for program in self.adapters:
            with self.subTest(program=program):
                self.restore_baseline()
                pin = sha(self.record)
                command = [
                    sys.executable,
                    str(program),
                    "handoff",
                    "--record",
                    str(self.record),
                    "--root",
                    str(self.root),
                    "--stream-cited-value",
                    "availability",
                    "--observe-cited-artifact",
                    "availability",
                ]
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                )

                def request(receipt):
                    message = {"reviewed_record_sha256": pin, "receipt": receipt}
                    process.stdin.write(json.dumps(message) + "\n")
                    process.stdin.flush()
                    return json.loads(process.stdout.readline())

                first = request(self.receipt("alpha"))
                self.write_target("beta")
                second = request(self.receipt("alpha"))
                third = request(self.receipt("beta"))
                (self.root / self.target).unlink()
                fourth = request(self.receipt("beta"))
                process.stdin.close()
                stderr = process.stderr.read()
                code = process.wait(timeout=10)
                process.stdout.close()
                process.stderr.close()

                states = [entry["report"]["cited_artifact_observation"]["state"]
                          for entry in (first, second, third, fourth)]
                self.assertEqual((code, stderr), (1, ""))
                self.assertEqual(states, ["matches", "mismatch", "matches", "unverified"])
                self.assertEqual([entry["sequence"] for entry in (first, second, third, fourth)],
                                 [1, 2, 3, 4])
                self.assertEqual(
                    third["report"]["cited_value_expectations"][0]["requested_cell"]["equals"],
                    "beta",
                )
                self.assertEqual(third["report"]["status"], "CONTINUE")


if __name__ == "__main__":
    unittest.main()
