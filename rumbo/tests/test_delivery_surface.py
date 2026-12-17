"""Run the real local and packaged handoff paths against owner/worker synthetic inputs."""
import hashlib
import importlib.util
from unittest.mock import patch
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

SOURCE = Path(__file__).resolve().parents[2]
SCRIPT = SOURCE / "rumbo/scripts/record.py"
OWNER_SURFACE = "installed-terminal-tool"
PROXY_SURFACE = "downloadable-web-preview"


class DeliverySurfaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sandbox = tempfile.TemporaryDirectory(prefix="rumbo packaged guard ")
        cls.addClassCleanup(sandbox.cleanup)
        pkg = Path(sandbox.name) / "codex.zip"
        subprocess.run([sys.executable, "-B", SOURCE / "scripts/package_release.py",
                        "--kind", "local", "--output", pkg], check=True, capture_output=True, timeout=20)
        with zipfile.ZipFile(pkg) as archive:
            archive.extractall(sandbox.name)
        cls.wrapper = Path(sandbox.name) / "rumbo/scripts/commitments.py"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="rumbo scoped fixture ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "project"
        self.metadata = self.root / ".rumbo"
        self.metadata.mkdir(parents=True)
        self.record = self.metadata / "record.json"
        self.pin = self.metadata / "delivery-scope-pin.json"
        self.scope = self.metadata / "delivery-scope.json"
        self.artifact = self.root / "package.bin"
        self.artifact.write_bytes(b"synthetic final artifact\n")
        self.proxy = self.root / "preview.txt"
        self.proxy.write_text("synthetic internal experiment\n")
        self.plan = self.root / "proposal.json"
        self.proof = Path(temporary.name) / "owner-observations.json"
        self.write_record()

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value, indent=2), encoding="utf-8")
        return DeliverySurfaceTest.sha(path)

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def write_record(self, outcome_id="SHIP", path=None):
        path = self.artifact if path is None else path
        self.write(self.record, {
            "version": 1, "objective": {"text": "Deliver tool", "quote": "Deliver tool."},
            "target": "disposable package", "items": [], "checks": [],
            "outcomes": [{"id": outcome_id, "text": "package", "owner": "fixture-owner",
                          "acceptance": "assess package", "status": "verified", "evidence": "fixture says green",
                          "artifacts": [{"path": path.name, "sha256": self.sha(path)}]}]})

    def approve(self, approval="fixture-v1", required=None):
        binding = dict(approval_id=approval, sha256=self.write(
            self.scope, {"version": 1, "approval_id": approval,
                         "required": {"SHIP": OWNER_SURFACE} if required is None else required,
                         "forbidden": [PROXY_SURFACE]}))
        self.write(self.pin, binding)
        self.binding = {"version": 1, "approval_id": approval, "approval_sha256": binding["sha256"]}

    def row(self, surface=OWNER_SURFACE, path=None, outcome="SHIP"):
        path = self.artifact if path is None else path
        return {"outcome": outcome, "surface": surface, "path": path.name, "sha256": self.sha(path)}

    def observed(self, surface=OWNER_SURFACE, path=None, **changes):
        return dict(dict(self.row(surface, path), purpose="delivery", passed=True, observed=True), **changes)

    def propose(self, *rows):
        self.write(self.plan, dict(self.binding, deliverables=list(rows)))

    def observe(self, *rows):
        return self.write(self.proof, dict(self.binding, observations=list(rows)))

    def cli(self, command="handoff", *extra, script=SCRIPT, stdin="", root=None):
        return subprocess.run(
            [sys.executable, "-B", script, command, "--record", self.record, "--root", root or self.root, *extra],
            input=stdin, text=True, capture_output=True, timeout=15,
        )

    def anchor(self):
        return ("--approved-scope-sha256", self.binding["approval_sha256"])

    def combined(self, digest):
        return (*self.anchor(), "--delivery-plan", self.plan, "--delivery-proof", self.proof,
                "--delivery-proof-sha256", digest)

    def held(self, result, text):
        self.assertEqual(result.returncode, 1, result.stderr or result.stdout)
        report = json.loads(result.stdout)
        gate = report.get("delivery_gate", report)
        self.assertEqual(gate["status"], "HOLD", report)
        self.assertNotEqual(report["status"], "COMPLETE")
        self.assertIn(text, gate["detail"])
        return report

    def direct_scope(self, checks):
        self.approve()
        scope = dict(json.loads(self.scope.read_text()), direct_checks=checks)
        digest = self.write(self.scope, scope)
        self.write(self.pin, {"approval_id": scope["approval_id"], "sha256": digest})
        self.binding["approval_sha256"] = digest
        self.propose(self.row())

    def test_direct_check_matches_the_current_record_attempt_and_real_surface(self):
        self.direct_scope({"SHIP": "launch.2"})
        direct = self.observed(check_id="launch.2", source="direct", record_sha256=self.sha(self.record))
        for script in (SCRIPT, self.wrapper):
            with self.subTest(script=script):
                good = self.observe(direct)
                check = self.cli("delivery-gate", "--stage", "external-delivery", *self.combined(good), script=script)
                self.assertEqual(check.returncode, 0, check.stderr or check.stdout)
                gate = json.loads(check.stdout)["delivery_gate"]
                self.assertEqual(gate["observation_sha256"], good)
                self.assertEqual(gate["direct_checks"], {"SHIP": "launch.2"})
                for changes in ({"check_id": "launch.1"}, {"source": "owner-report"}, {"source": "proxy"},
                                {"record_sha256": "0" * 64}, {"passed": False}, {"observed": False},
                                {"surface": PROXY_SURFACE}):
                    with self.subTest(changes=changes):
                        digest = self.observe(dict(direct, **changes))
                        self.held(self.cli("handoff", *self.combined(digest), script=script), "SHIP")
                for rows, reason in (([], "SHIP"), ([self.observed(purpose="internal")], "SHIP"),
                                     ([self.observed()], "SHIP"), ([direct, direct], "competing")):
                    digest = self.observe(*rows)
                    self.held(self.cli("handoff", *self.combined(digest), script=script), reason)

    def test_receipt_cannot_survive_changed_acceptance_on_the_same_bytes(self):
        self.direct_scope({"SHIP": "launch.2"})
        digest = self.observe(self.observed(check_id="launch.2", source="direct",
                                            record_sha256=self.sha(self.record)))
        flags = (*self.combined(digest), "--receipt-for", "SHIP")
        self.assertEqual(self.cli("handoff", *flags).returncode, 0)
        document = json.loads(self.record.read_text())
        document["outcomes"][0].update(owner="test-worker", acceptance="Open the installed tool offline",
                                       resume={"mode": "background", "limits": "Offline only",
                                               "recheck": "Run the installed command"})
        self.write(self.record, document)
        held = self.held(self.cli("handoff", *flags), "SHIP")
        self.assertEqual(held["status"], "BOUNDED")
        self.assertEqual(held["outcome"]["owner"], "test-worker")
        self.assertEqual(held["outcome"]["resume"], document["outcomes"][0]["resume"])
        self.assertEqual(held["target"], document["target"])
        self.assertEqual(held["delivery_gate"]["recheck_outcome"], "SHIP")
        streamed = self.cli("handoff", "--stream", *flags, stdin=self.sha(self.record) + "\n")
        self.assertEqual(json.loads(streamed.stdout)["report"], held)

    def test_guarded_record_reread_holds_on_a_mid_observation_change_or_removal(self):
        spec = importlib.util.spec_from_file_location("guard_snapshot", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.direct_scope({"SHIP": "launch.2"})
        before = self.record.read_bytes()
        pin = self.sha(self.record)
        digest = self.observe(self.observed(check_id="launch.2", source="direct", record_sha256=pin))
        inputs = (self.plan, self.proof, digest, self.binding["approval_sha256"])
        original = module._observe_outcome_artifacts
        for stage in ("handoff", "external-delivery"):
            for change in ("replace", "remove", "unchanged"):
                with self.subTest(stage=stage, change=change):
                    self.record.write_bytes(before)

                    def observe(*args, **kwargs):
                        observed = original(*args, **kwargs)
                        if change == "remove":
                            self.record.unlink()
                        if change == "replace":
                            replacement = self.record.with_suffix(".replacement")
                            revised = json.loads(before)
                            revised["outcomes"][0]["acceptance"] = "Recheck the revised edition"
                            self.write(replacement, revised)
                            replacement.replace(self.record)
                        return observed

                    with patch.object(module, "_observe_outcome_artifacts", observe):
                        result = module._handoff_result(str(self.record), str(self.root), pin,
                                                        delivery_inputs=inputs, delivery_stage=stage)
                    report = result["report"]
                    observed = (result["exit_code"], report["status"], report["delivery_gate"]["status"])
                    if change == "unchanged":
                        self.assertEqual(observed, (0, "COMPLETE", "PASS"))
                    else:
                        self.assertEqual(observed, (1, "BOUNDED", "HOLD"))
                        self.assertIn("record", report["delivery_gate"]["detail"])

    def test_direct_check_rejects_extra_delivery_but_allows_internal_observations(self):
        self.direct_scope({"SHIP": "open.1"})
        direct = self.observed(check_id="open.1", source="direct", record_sha256=self.sha(self.record))
        extra = self.observed(outcome="UNPLANNED")
        for row in (extra, dict(direct, outcome="UNPLANNED")):
            digest = self.observe(direct, row)
            self.held(self.cli("handoff", *self.combined(digest)), "unplanned")
        digest = self.observe(direct, dict(extra, purpose="internal"))
        self.assertEqual(self.cli("handoff", *self.combined(digest)).returncode, 0)
        self.approve()
        self.propose(self.row())
        legacy = self.observe(self.observed(), extra)
        self.assertEqual(self.cli("handoff", *self.combined(legacy)).returncode, 0)

    def test_direct_check_scope_must_cover_the_whole_plan(self):
        for checks in (None, [], {}, {"SHIP": ""}, {"SHIP": False}, {"OTHER": "open.2"},
                       {"SHIP": "open.2", "OTHER": "extra"}):
            self.direct_scope(checks)
            self.held(self.cli("delivery-gate", "--stage", "dispatch", *self.anchor(),
                                "--delivery-plan", self.plan), "direct_checks")
        self.direct_scope({"SHIP": "open.2"})
        dispatch = self.cli("delivery-gate", "--stage", "dispatch", *self.anchor(), "--delivery-plan", self.plan)
        self.assertEqual(dispatch.returncode, 0, dispatch.stdout)

    def test_unconfigured_legacy_handoff_unchanged_on_both_entrypoints(self):
        for script in (SCRIPT, self.wrapper):
            with self.subTest(script=script):
                result = self.cli(script=script)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], "COMPLETE")
                self.assertNotIn("delivery_gate", report)
        self.held(self.cli("delivery-gate", "--stage", "dispatch"), "no protected owner approval")

    def test_omission_cannot_fall_back_to_legacy_status_after_opt_in(self):
        self.approve()
        for script in (SCRIPT, self.wrapper):
            for command, extra in (("handoff", ()), ("delivery-gate", ("--stage", "external-delivery"))):
                with self.subTest(script=script, command=command):
                    self.held(self.cli(command, *extra, script=script), "host-pinned owner scope")
                    self.held(self.cli(command, *extra, *self.anchor(), script=script), "delivery plan is required")
        self.scope.unlink()
        self.held(self.cli(), "its independent approval pin is missing")

    def test_dispatch_is_separate_from_delivery_and_rejects_proxy_and_dropped_scope(self):
        self.approve()
        action = ("delivery-gate", "--stage", "dispatch", *self.anchor(), "--delivery-plan", self.plan)
        self.propose({"outcome": "SHIP", "surface": PROXY_SURFACE})
        self.held(self.cli(*action, script=self.wrapper), "forbidden surface")
        self.propose({"outcome": "SHIP", "surface": "another-unknown-surface"})
        self.held(self.cli(*action), "does not match the owner-required outcomes")
        self.propose()
        self.held(self.cli(*action), "does not match the owner-required outcomes")
        self.propose({"outcome": "SHIP", "surface": OWNER_SURFACE})
        self.record.unlink()  # dispatch draws authority from the owner pin, not a worker ledger
        for script in (SCRIPT, self.wrapper):
            valid = self.cli(*action, script=script)
            self.assertEqual((valid.returncode, json.loads(valid.stdout)["status"]), (0, "PASS"), valid.stderr)

    def test_dispatch_rejects_a_record_pin_instead_of_ignoring_it(self):
        self.approve()
        self.propose({"outcome": "SHIP", "surface": OWNER_SURFACE})
        options = ("--stage", "dispatch", *self.anchor(), "--delivery-plan", self.plan,
                   "--reviewed-record-sha256", self.sha(self.record))
        for script in (SCRIPT, self.wrapper):
            result = self.cli("delivery-gate", *options, script=script)
            self.assertEqual(result.returncode, 2, result.stderr or result.stdout)
            report = json.loads(result.stdout)
            self.assertEqual((report["stage"], report["status"]), ("dispatch", "HOLD"))
            self.assertIn("does not accept --reviewed-record-sha256", report["detail"])

    def test_worker_cannot_redefine_scope_from_the_same_file_path_or_ledger(self):
        self.approve()
        self.write_record(path=self.proxy)
        self.propose(self.row(PROXY_SURFACE, self.proxy))
        matching_worker_receipt = self.observe(self.observed(PROXY_SURFACE, self.proxy))
        self.held(self.cli("handoff", *self.combined(matching_worker_receipt)), "forbidden surface")
        # Same scope filename but changed bytes, with even the plan and receipts updated.
        altered = self.write(self.scope, {"version": 1, "approval_id": "fixture-v1",
                                          "required": {"SHIP": PROXY_SURFACE}, "forbidden": [OWNER_SURFACE]})
        self.binding["approval_sha256"] = altered
        self.propose(self.row(PROXY_SURFACE, self.proxy))
        forged = self.observe(self.observed(PROXY_SURFACE, self.proxy))
        self.held(self.cli("handoff", *self.combined(forged)), "scope bytes do not match")
        # Correct bytes/digest but pin points to a different approval event.
        self.write(self.pin, {"approval_id": "another-event", "sha256": altered})
        self.held(self.cli("handoff", *self.combined(forged)), "approval ID does not match")

    def test_stale_original_scope_and_proof_cannot_survive_owner_revision(self):
        self.approve()
        self.propose(self.row())
        original = self.observe(self.observed())
        self.approve(approval="fixture-v2")
        self.held(self.cli("handoff", *self.combined(original)), "delivery plan is not bound to the current owner approval")
        self.propose(self.row())
        self.held(self.cli("handoff", *self.combined(original)), "observations is not bound to the current owner approval")
        revised = self.observe(self.observed())
        result = self.cli("handoff", *self.combined(revised), "--receipt-for", "SHIP")
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(json.loads(result.stdout)["delivery_gate"]["approval_id"], "fixture-v2")

    def test_internal_success_is_useful_but_never_external_proof_even_on_same_surface(self):
        self.approve()
        self.propose(self.row())
        proxy = self.observed(PROXY_SURFACE, self.proxy, purpose="internal")
        exact_internal = self.observed(purpose="internal")
        self.held(self.cli("handoff", *self.combined(self.observe(proxy, exact_internal))), "no matching observed passing")
        self.held(self.cli("handoff", *self.combined(self.observe(self.observed(PROXY_SURFACE, self.proxy)))), "no matching")
        good = self.observe(proxy, exact_internal, self.observed())
        for script in (SCRIPT, self.wrapper):
            run = self.cli("delivery-gate", "--stage", "external-delivery", *self.combined(good), script=script)
            report = json.loads(run.stdout)
            self.assertEqual((run.returncode, report["status"], report["delivery_gate"]["status"]), (0, "COMPLETE", "PASS"))
            self.assertEqual(report["delivery_gate"]["verified_deliverables"], [self.row()])

    def test_observation_digest_or_exact_path_bytes_cannot_be_substituted(self):
        self.approve()
        self.propose(self.row())
        digest = self.observe(self.observed())
        self.proof.write_text("{}")
        self.held(self.cli("handoff", *self.combined(digest)), "caller-pinned observation digest")
        unobserved = self.observe(self.observed(observed=False))
        self.held(self.cli("handoff", *self.combined(unobserved)), "no matching observed passing")
        mismatched = self.observe(self.observed(path=self.proxy))
        self.held(self.cli("handoff", *self.combined(mismatched)), "no matching observed passing")
        duplicate = self.observe(self.observed(), self.observed(passed=False))
        self.held(self.cli("handoff", *self.combined(duplicate)), "competing receipts")
        good = self.observe(self.observed())
        self.artifact.write_bytes(b"same path, different artifact")
        self.held(self.cli("handoff", *self.combined(good)), "no current exact verified outcome artifact")

    def test_worker_dropping_outcome_remains_visible_in_external_guard(self):
        self.approve()
        self.propose(self.row())
        self.write_record(outcome_id="RENAMED")
        digest = self.observe(self.observed())
        self.held(self.cli("handoff", *self.combined(digest)), "no current exact verified outcome artifact for SHIP")

    def test_stream_and_compact_receipt_keep_guard_enabled(self):
        self.approve()
        pin = self.sha(self.record)
        flags = ("--stream", "--receipt-for", "SHIP")
        missing = self.cli("handoff", *flags, stdin=pin + "\n", script=self.wrapper)
        row = json.loads(missing.stdout)
        self.assertEqual((missing.returncode, row["exit_code"], row["report"]["delivery_gate"]["status"]), (1, 1, "HOLD"))
        self.assertEqual(row["report"]["outcome"]["effective_status"], "verified")  # saved bytes, not scope
        self.assertEqual(row["report"]["status"], "BOUNDED")
        self.propose(self.row())
        digest = self.observe(self.observed())
        present = self.cli("handoff", *flags, *self.combined(digest), stdin=pin + "\n", script=self.wrapper)
        row = json.loads(present.stdout)
        self.assertEqual((present.returncode, row["exit_code"], row["report"]["delivery_gate"]["status"]), (0, 0, "PASS"))

    def test_host_anchor_prevents_both_files_removed_or_replaced(self):
        self.approve()
        host_anchor = self.anchor()
        self.propose(self.row())
        initially_observed = self.observe(self.observed())
        for path in (self.pin, self.scope):
            path.unlink()
        for script in (SCRIPT, self.wrapper):
            self.held(self.cli("handoff", *host_anchor, script=script), "no protected owner approval")
            self.held(self.cli("delivery-gate", "--stage", "dispatch", *host_anchor, script=script),
                      "no protected owner approval")
        # Coherent new files and proof are not a new authorized owner revision.
        self.approve(approval="unapproved-other-v1", required={"SHIP": "different-tool"})
        self.propose(self.row("different-tool"))
        new_proof = self.observe(self.observed("different-tool"))
        self.assertNotEqual(initially_observed, new_proof)
        explicit = (*host_anchor, "--delivery-plan", self.plan, "--delivery-proof", self.proof,
                    "--delivery-proof-sha256", new_proof)
        for script in (SCRIPT, self.wrapper):
            self.held(self.cli("delivery-gate", "--stage", "external-delivery", *explicit, script=script),
                      "local scope differs from the independently pinned owner approval")

    def test_legacy_symlink_is_unchanged_but_cannot_supply_delivery_controls(self):
        generic = {script: self.cli(script=script) for script in (SCRIPT, self.wrapper)}
        relocated = self.root.parent / "relocated-record-dir"
        self.metadata.rename(relocated)
        self.metadata.symlink_to(relocated, target_is_directory=True)
        for script in (SCRIPT, self.wrapper):
            legacy = self.cli(script=script)
            self.assertEqual((legacy.returncode, legacy.stdout), (0, generic[script].stdout))
            self.assertNotIn("delivery_gate", json.loads(legacy.stdout))
            # No control is present, but any explicit guard request still fails closed.
            self.held(self.cli("handoff", "--approved-scope-sha256", "a" * 64, script=script),
                      "delivery control directory must not be a symlink")
            self.held(self.cli("handoff", "--delivery-plan", "", script=script),
                      "delivery control directory must not be a symlink")
        # Each control must trigger HOLD independently; a dangling symlink still
        # counts as a configured entry. The guard must not open it.
        self.pin.symlink_to(relocated / "unknown-pin")
        for script in (SCRIPT, self.wrapper):
            self.held(self.cli(script=script), "delivery control directory must not be a symlink")
        self.pin.unlink()
        self.scope.symlink_to(relocated / "unknown-scope")
        for script in (SCRIPT, self.wrapper):
            self.held(self.cli(script=script), "delivery control directory must not be a symlink")

    def test_absent_or_symlinked_owner_pin_is_not_an_accepted_opt_out(self):
        self.approve()
        keep = self.pin.with_suffix(".backup")
        self.pin.rename(keep)
        self.held(self.cli(), "independent approval pin is missing")
        self.pin.symlink_to(keep)
        self.held(self.cli(), "bounded regular file")


if __name__ == "__main__":
    unittest.main()
