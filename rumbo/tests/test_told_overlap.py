"""Synthetic overlap tests. The outer hook is paused, the inner hook is a real subprocess."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
import record
import test_told_scope as fixture


class DisclosureOrderingTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.ToldScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        env = mock.patch.dict(os.environ, RUMBO_STATE_DIR=str(self.f.state))
        env.start()
        self.addCleanup(env.stop)

    def overlap(self, target, inner, command="stop-gate", reply=fixture.DISCLOSE):
        original = getattr(record, target)
        calls = []

        def barrier(*args, **kwargs):
            if not calls:
                calls.append(target)
                inner()
            return original(*args, **kwargs)

        out = io.StringIO()
        payload = dict(session_id="s", prompt="Next", last_assistant_message=reply,
                       transcript_path=str(self.f.transcript))
        with mock.patch.object(record, target, barrier), redirect_stdout(out), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))):
            self.assertEqual(record.main([command, "--record", str(self.f.path)]), 0)
        self.assertEqual(calls, [target])
        self.assertNotIn("GATE_ERROR", out.getvalue())

    def resolve(self):
        self.f.doc["checks"][0]["total_cap"] = 600
        self.f.save()
        self.assertNotIn("CONFLICT C1:", self.f.call("show"))

    def restore(self):
        self.f.doc["checks"][0]["total_cap"] = 500
        self.f.save()

    def test_observed_resolution_before_pending_disclosure(self):
        self.overlap("_remember_told", self.resolve)
        self.restore()
        self.f.owed()

    def test_observed_resolution_then_restore_before_pending_disclosure(self):
        def interleave():
            self.resolve()
            self.restore()
            self.assertIn("CONFLICT C1:", self.f.call("show").partition("Already told")[0])

        self.overlap("_remember_told", interleave)
        self.f.owed()

    def test_stale_show_cannot_prune_newer_disclosure(self):
        self.f.doc["checks"][0]["amounts"] = [350]
        self.f.save()

        def later_stop():
            self.f.doc["checks"][0]["amounts"] = [350, 200]
            self.f.save()
            self.f.tell()

        self.overlap("_current_told", later_stop, command="show")
        self.f.unchanged()

    def test_stale_clear_cannot_delete_newer_disclosure(self):
        self.f.doc["checks"][0]["amounts"] = [350]
        self.f.save()

        def later_stop():
            self.f.doc["checks"][0]["amounts"] = [350, 200]
            self.f.save()
            self.f.tell()

        self.overlap("_remember_told", later_stop, reply=fixture.SILENT)
        self.f.unchanged()

    def test_two_complementary_disclosures_merge_in_both_orders(self):
        self.f.doc["checks"].append({"id": "C2", "kind": "before", "first": "03-20",
                                     "second": "03-12", "refs": ["I3"]})
        self.f.save()
        date = "March 20 comes after March 12."
        for n, (first, second) in enumerate(((fixture.DISCLOSE, date), (date, fixture.DISCLOSE))):
            with self.subTest(first=first):
                self.f.path = self.f.root / ("project%d" % n) / "record.json"
                self.f.save()
                self.overlap("_remember_told", lambda: self.f.call("stop-gate", second), reply=first)
                shown = self.f.call("show").partition("Already told the user")[2]
                self.assertIn("CONFLICT C1:", shown)
                self.assertIn("CONFLICT C2:", shown)
                self.assertEqual(self.f.call("stop-gate"), "")

    def test_stale_merge_cannot_revive_sibling_pruned_by_show(self):
        self.f.doc["checks"].append({"id": "C2", "kind": "before", "first": "03-20",
                                     "second": "03-12", "refs": ["I3"]})
        self.f.save()
        self.assertIn("C2: FAIL", self.f.call("stop-gate", fixture.DISCLOSE))
        self.overlap("_remember_told", self.resolve, reply="March 20 comes after March 12.")
        self.restore()
        self.assertIn("CONFLICT C1:", self.f.call("show").partition("Already told")[0])
        self.assertIn("C1: FAIL", self.f.call("stop-gate"))

    def test_same_revision_repeated_disclosure_stays_quiet(self):
        self.overlap("_remember_told", self.f.tell)
        self.f.unchanged()

    def test_serial_rewrite_unrelated_to_conflict_keeps_suppression(self):
        self.f.tell()
        self.f.doc["items"][1]["text"] = "Updated envelopes"
        self.f.save()
        self.f.unchanged()

    def test_recurrence_after_observer_with_indistinguishable_file_stamps(self):
        def interleave():
            self.resolve()
            self.restore()
            self.assertIn("CONFLICT C1:", self.f.call("show").partition("Already told")[0])

        # Model a filesystem that cannot distinguish these in-place rewrites.
        # The two observers are unmodified real subprocesses.
        with mock.patch.object(record, "_told_revision", return_value=(1,) * 5, create=True):
            self.overlap("_remember_told", interleave)
        self.f.owed()

    def test_same_size_write_without_observer_is_checked_by_content(self):
        def revise():
            before = self.f.path.stat().st_size
            self.f.doc["checks"][0]["total_cap"] = 600
            self.f.save()
            self.assertEqual(self.f.path.stat().st_size, before)

        with mock.patch.object(record, "_told_revision", return_value=(1,) * 5, create=True):
            self.overlap("_remember_told", revise)
        self.restore()
        self.f.owed()

    def test_held_lock_does_not_grant_credit_or_destroy_valid_state(self):
        import fcntl
        self.f.tell()
        marker, = self.f.state.glob("*.told")
        prior = marker.read_bytes()
        with open(str(marker) + ".lock", "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.f.owed()
            self.assertEqual(marker.read_bytes(), prior)
        self.f.unchanged()

    def test_serial_clear_removes_credit_before_recurrence(self):
        self.f.tell()
        self.f.doc["checks"][0]["amounts"] = [350]
        self.f.save()
        self.f.tell(fixture.SILENT)
        self.assertFalse(list(self.f.state.glob("*.told")))
        self.f.doc["checks"][0]["amounts"] = [350, 200]
        self.f.save()
        self.f.owed()


if __name__ == "__main__":
    unittest.main()
