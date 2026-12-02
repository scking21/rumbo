import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rumbo.steering import inspect_trace, MAX_EVENTS


def e(event_type, **kwargs):
    return {"type": event_type, **kwargs}


B = e("bind", scope="notes", lane="socket-a", parent="p")
A = e("accepted", lane="socket-a", parent="p", steer="s")
C = e("committed", lane="socket-a", parent="p", successor="q", steers=["s"])
P = dict(A, type="pending")
F = dict(A, type="failed")
D = e("disconnect", lane="socket-a")


def work(scope="notes", action="write-1", generation=0, finish=None):
    start = dict(scope=scope, action=action, generation=generation)
    return [e("started", **start)] + ([e("finished", result=finish, **start)] if finish else [])


class SteeringTrace(unittest.TestCase):
    def inspect(self, *events):
        return inspect_trace(list(events))

    def test_accepted_or_pending_is_not_a_commit(self):
        for update in ([A], [A, P]):
            result = inspect_trace([B] + work(finish="verified") + update + work(action="write-2"))
            self.assertEqual(result["scopes"]["notes"]["generation"], 0)
            self.assertFalse(result["scopes"]["notes"]["current_receipts_verified"])
            self.assertEqual(len(result["actions"]), 2)
            self.assertFalse(result["actions"][1]["eligible"])

    def test_cutover_and_late_tool_effect_are_separate(self):
        first = work(finish="verified")
        r = self.inspect(B, first[0], A, C, first[1])
        self.assertEqual(r["actions"][0]["result"], "verified")
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        r = self.inspect(B, first[0], A, C, first[1], *work(action="new", generation=1, finish="verified"))
        self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])

    def test_only_affected_scope_is_fenced(self):
        r = self.inspect(B, e("bind", scope="assets", lane="assets", parent="a"),
                         A, *work(action="blocked"), *work(scope="assets", finish="verified"))
        self.assertTrue(r["scopes"]["assets"]["current_receipts_verified"])
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])

    def test_acceptance_after_unrelated_or_mismatched_parent(self):
        for update in (dict(A, lane="other"), dict(A, parent="other"), C):
            r = self.inspect(B, update)
            self.assertTrue(r["diagnoses"])
            self.assertEqual(r["scopes"]["notes"]["generation"], 0)

    def test_missing_positive_transport_evidence_fences_only_affected_scope(self):
        second = e("bind", scope="sibling", lane="B", parent="p")
        for unknown in (P, C):
            r = self.inspect(B, second, *work(finish="verified"), unknown,
                             *work(scope="sibling", finish="verified"))
            self.assertTrue(r["scopes"]["notes"]["incomplete_trace"])
            self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
            self.assertTrue(r["scopes"]["sibling"]["current_receipts_verified"])

    def test_unknown_scope_evidence_never_looks_complete(self):
        start, finish = work(finish="verified")
        unknown_finish = dict(finish, action="unseen", result="failed")
        for update in (F, dict(A, parent="never-seen"), unknown_finish):
            result = self.inspect(B, start, finish, update)
            self.assertTrue(result["scopes"]["notes"]["incomplete_trace"])
            self.assertFalse(result["scopes"]["notes"]["current_receipts_verified"])
        duplicate = self.inspect(B, start, finish, finish)
        self.assertTrue(duplicate["scopes"]["notes"]["current_receipts_verified"])

    def test_malformed_bound_and_unexplained_prior_events_are_not_harmless(self):
        verified = work(generation=1, finish="verified")
        for unexplained in (dict(A, parent="q", steer=""), dict(F, steer="never-seen"),
                            dict(C, steers=["not-the-original-commit"])):
            r = self.inspect(B, A, C, *verified, unexplained)
            self.assertTrue(r["scopes"]["notes"]["incomplete_trace"])
            self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        for known in (A, C):
            r = self.inspect(B, A, C, *verified, known)
            self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])

    def test_committed_update_cannot_also_fail(self):
        sibling = e("bind", scope="sibling", lane="b", parent="p")
        good = work(generation=1, finish="verified")
        r = self.inspect(B, sibling, A, C, *good, F,
                         *work(scope="sibling", finish="verified"))
        self.assertTrue(r["scopes"]["notes"]["incomplete_trace"])
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        self.assertEqual(r["steering"][0]["status"], "committed")
        self.assertTrue(r["scopes"]["sibling"]["current_receipts_verified"])
        z = dict(A, steer="z")
        resolve = dict(F, type="resolved", evidence="owner-withdrawal")
        r = self.inspect(B, A, z, F, resolve, dict(C, steers=["z"]), *good, F)
        self.assertFalse(r["scopes"]["notes"]["incomplete_trace"])
        self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])

    def test_queue_cap_cannot_hide_an_accepted_update(self):
        ids = [str(i) for i in range(257)]
        result = self.inspect(B, *(dict(A, steer=i) for i in ids),
                              dict(C, steers=ids[:256]), *work(generation=1, finish="verified"))
        self.assertTrue(result["scopes"]["notes"]["incomplete_trace"])
        self.assertFalse(result["scopes"]["notes"]["current_receipts_verified"])

    def test_fifo_and_scope_local_ids(self):
        z = dict(A, steer="z")
        invalid = (dict(C, steers=["z", "s"]), dict(C, steers=["s"]),
                   dict(C, steers=["s", "s"]), dict(C, successor="p"))
        for candidate in invalid:
            r = self.inspect(B, A, z, candidate)
            self.assertEqual(r["scopes"]["notes"]["queued"], ["s", "z"])
        r = self.inspect(B, A, z, dict(C, steers=["s", "z"]), C)
        self.assertEqual(r["scopes"]["notes"]["generation"], 1)
        self.assertEqual(r["diagnoses"], [{"index": 4, "code": "stale_parent"}])

    def test_failed_needs_explicit_resolution_no_silent_green(self):
        r = self.inspect(B, *work(finish="verified"), A, P, F)
        self.assertEqual(r["steering"][0]["status"], "failed")
        self.assertEqual(r["scopes"]["notes"]["generation"], 0)
        self.assertEqual(r["scopes"]["notes"]["unresolved"], [{"parent": "p", "steer": "s"}])
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        fix = dict(A, type="resolved", evidence="owner-verified-withdrawal")
        r = self.inspect(B, A, F, fix, *work(finish="verified"))
        self.assertEqual(r["steering"][0]["resolution_evidence"], "owner-verified-withdrawal")
        self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])

    def test_resolved_failure_can_recover_after_observed_fenced_action(self):
        rescue = dict(A, type="resolved", evidence="reviewed-withdrawal")
        old = work(action="in-flight", finish="verified")
        later = work(action="fresh-read-back", finish="verified")
        r = self.inspect(B, A, *old, F, rescue, *later)
        self.assertFalse(r["actions"][0]["eligible"])
        self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])
        r = self.inspect(B, A, old[0], F, rescue, *later, old[1])
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])

    def test_unrelated_commit_does_not_resolve_failed_update(self):
        z = dict(A, steer="z")
        r = self.inspect(B, A, z, F, dict(C, steers=["z"]), *work(generation=1, finish="verified"))
        self.assertEqual(r["scopes"]["notes"]["generation"], 1)
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        self.assertEqual(r["actions"][0]["result"], "verified")
        self.assertFalse(r["actions"][0]["eligible"])

    def test_actual_late_side_effect_is_preserved_not_promoted(self):
        start, finish = work(finish="verified")
        r = self.inspect(B, A, start, C, finish, *work(action="new", generation=1, finish="verified"))
        self.assertEqual(r["actions"][0]["result"], "verified")
        self.assertFalse(r["actions"][0]["eligible"])
        self.assertEqual(r["diagnoses"][0]["code"], "fenced_start")
        self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])

    def test_disconnect_faces_uncertainty_even_if_accepted_later_fails(self):
        r = self.inspect(B, A, D, F, *work(finish="verified"))
        self.assertTrue(r["scopes"]["notes"]["uncertain"])
        self.assertFalse(r["actions"][0]["eligible"])

    def test_late_old_effect_requires_fresh_read_back(self):
        first = work(finish="verified")
        new = work(generation=1, action="new", finish="verified")
        r = self.inspect(B, first[0], A, C, *new)
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        r = self.inspect(B, first[0], A, C, *new, first[1])
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        self.assertEqual(r["diagnoses"][-1]["code"], "late_prior_generation_finish")
        r = self.inspect(B, first[0], A, C, *new, first[1],
                         *work(generation=1, action="read-back", finish="verified"))
        self.assertTrue(r["scopes"]["notes"]["current_receipts_verified"])

    def test_do_not_reuse_operation_key_after_cutover(self):
        r = self.inspect(B, *work(), A, C, *work(generation=1))
        self.assertEqual(len(r["actions"]), 1)
        self.assertEqual(r["diagnoses"][-1]["code"], "conflicting_action_identity")
        self.assertTrue(r["scopes"]["notes"]["incomplete_trace"])

    def test_multiple_actions_do_not_treat_one_green_as_all_green(self):
        for status in (None, "failed", "unknown"):
            r = self.inspect(B, *work(action="unverified", finish=status), *work(finish="verified"))
            self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])

    def test_malformed_event_is_diagnostic_not_implied_success(self):
        r = self.inspect(B, ["accepted"], e(["committed"]), dict(C, steers=[[]]),
                         e("started", scope="notes", action="a", generation=True))
        self.assertEqual(len(r["diagnoses"]), 4)
        self.assertFalse(r["scopes"]["notes"]["current_receipts_verified"])
        with self.assertRaises(ValueError):
            inspect_trace({})
        with self.assertRaises(ValueError):
            inspect_trace([None] * (MAX_EVENTS + 1))

    def test_cli_is_read_only_and_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "trace.json"
            contents = json.dumps([B, A, C, *work(generation=1, finish="verified")])
            p.write_text(contents)
            call = [sys.executable, "-m", "rumbo", "--root", tmp, "steering", "--input", str(p)]
            self.assertTrue(json.loads(subprocess.check_output(call))["scopes"]["notes"]["current_receipts_verified"])
            self.assertEqual(p.read_text(), contents)
            self.assertEqual(list(Path(tmp).iterdir()), [p])
            p.write_text('[{"type":"bind","type":"finished"}]')
            self.assertEqual(subprocess.run(call, capture_output=True).returncode, 2)
