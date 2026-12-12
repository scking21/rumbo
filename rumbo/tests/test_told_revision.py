"""Synthetic recurrence with unmodified shell hooks and a bounded, explicit lock barrier."""
from contextlib import redirect_stdout
import fcntl
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "tests"))
sys.path.insert(0, str(PLUGIN / "scripts"))
import record
import test_told_scope as fixture


class StableReadTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.ToldScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.path = self.f.root / "project" / ".rumbo" / "record.json"
        self.f.path.parent.mkdir(parents=True)
        self.f.save()
        self.path = self.f.path

    def shell(self, cmd, reply=fixture.SILENT, edit=None):
        project = self.path.parents[1]
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(PLUGIN), CLAUDE_PROJECT_DIR=str(project),
                   RUMBO_STATE_DIR=str(self.f.state), PYTHONDONTWRITEBYTECODE="1")
        payload = dict(session_id="s", prompt="Next", last_assistant_message=reply,
                       transcript_path=str(self.f.transcript))
        if edit:
            path, = self.f.state.glob("*.told.lock")
            lock = path.open("a+")
            fcntl.flock(lock, fcntl.LOCK_EX)
        with subprocess.Popen([str(PLUGIN / "scripts" / (cmd + ".sh"))], cwd=project, env=env, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            child.stdin.write(json.dumps(payload))
            child.stdin.close()
            child.stdin = None
            if edit:
                try:
                    until = time.monotonic() + 5
                    while not any(self.f.state.glob("*/next.told")):
                        self.assertIsNone(child.poll(), "hook exited before marker staging")
                        self.assertLess(time.monotonic(), until)
                        time.sleep(0.001)
                    edit()
                finally:
                    lock.close()
            out, err = child.communicate(timeout=10)
            self.assertEqual((child.returncode, err), (0, ""))
            for text in ("GATE_ERROR", "UNVERIFIED", "record invalid"):
                self.assertNotIn(text, out)
            return out

    def touch(self):
        info = self.path.stat()
        os.utime(self.path, ns=(info.st_atime_ns, info.st_mtime_ns + 12345678))
        self.assertNotEqual(info.st_mtime_ns, self.path.stat().st_mtime_ns)

    def replace(self, content):
        old = self.path.stat()
        new = self.path.with_name("save.json")
        new.write_bytes(content)
        new.replace(self.path)
        self.assertNotEqual(old.st_ino, self.path.stat().st_ino)

    def observe(self, cmd, edit, sibling=False):
        if sibling:
            self.f.doc["checks"].append({"id": "C2", "kind": "before", "first": "03-20",
                                         "second": "03-12", "refs": ["I3"]})
            self.f.save()
        self.assertEqual(self.shell("stop-gate", fixture.BOTH if sibling else fixture.DISCLOSE), "")
        original = self.path.read_bytes()
        self.f.doc["checks"][0]["amounts"] = [350]
        self.f.save()
        current = self.path.read_bytes()
        observed = self.shell(cmd, edit=edit)
        self.assertNotIn("CONFLICT C1:", observed)
        self.assertEqual(self.path.read_bytes(), current)
        self.path.write_bytes(original)
        stop = self.shell("stop-gate")
        summary = self.shell("show")
        self.assertIn("C1: FAIL", stop, summary)
        self.assertIn("CONFLICT C1:", summary.partition("Already told")[0])
        if sibling:
            self.assertIn("CONFLICT C2:", summary.partition("Already told")[2])
            self.assertNotIn("C2: FAIL", stop)

    def test_touch_show(self):
        self.observe("show", self.touch)

    def test_touch_stop(self):
        self.observe("stop-gate", self.touch)

    def test_identical_atomic_save_show_preserves_sibling(self):
        self.observe("show", lambda: self.replace(self.path.read_bytes()), sibling=True)

    def test_identical_atomic_save_stop_preserves_sibling(self):
        self.observe("stop-gate", lambda: self.replace(self.path.read_bytes()), sibling=True)

    def test_stable_record_control(self):
        self.observe("show", lambda: None)

    def marker_bytes(self):
        return {p.name: p.read_bytes() for p in self.f.state.glob("*.told*") if p.is_file()}

    def supersede(self, edit):
        self.assertEqual(self.shell("stop-gate", fixture.DISCLOSE), "")
        old = self.marker_bytes()
        self.assertEqual(len(old), 2)
        original = self.path.read_bytes()
        self.f.doc["checks"][0]["amounts"] = [350]
        self.f.save()
        self.shell("show", edit=lambda: edit(original))
        self.assertEqual(self.marker_bytes(), old)

    def test_changed_contents_reject_stale_prune(self):
        self.supersede(self.path.write_bytes)

    def test_atomic_other_contents_reject_stale_prune(self):
        self.supersede(self.replace)

    def test_removal_rejects_stale_prune(self):
        self.supersede(lambda _: self.path.unlink())

    def test_redirect_to_identical_contents_rejects_stale_prune(self):
        def redirect(_):
            target = self.f.root / "other-record.json"
            target.write_bytes(self.path.read_bytes())
            self.path.unlink()
            self.path.symlink_to(target)
        self.supersede(redirect)

    def local_stop(self, target, at, edit):
        # Inject movement after a specific real read or merge, before publication.
        original = getattr(record, target)
        calls = []

        def barrier(*args, **kwargs):
            answer = original(*args, **kwargs)
            calls.append(True)
            if len(calls) == at:
                edit()
            return answer

        payload = dict(session_id="s", last_assistant_message=fixture.DISCLOSE,
                       transcript_path=str(self.f.transcript))
        stream = io.StringIO()
        with mock.patch.object(record, target, barrier), redirect_stdout(stream), \
                mock.patch.dict(os.environ, RUMBO_STATE_DIR=str(self.f.state)), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))):
            self.assertEqual(record.main(["stop-gate", "--record", str(self.path)]), 0)
        self.assertGreaterEqual(len(calls), at)
        self.assertNotIn("GATE_ERROR", stream.getvalue())

    def settle(self):
        self.f.doc["checks"][0]["amounts"] = [350]
        self.f.save()

    def fresh_after_move(self, target, at):
        original = self.path.read_bytes()
        self.local_stop(target, at, self.settle)
        self.assertNotEqual(self.path.read_bytes(), original)
        self.path.write_bytes(original)
        self.assertIn("C1: FAIL", self.shell("stop-gate"))

    def test_movement_during_locked_merge_read_rejects_late_addition(self):
        # The first read loads the record, the next observes, the third merges.
        self.fresh_after_move("_read_record_bytes", 3)

    def test_movement_after_merge_rejects_late_addition(self):
        self.fresh_after_move("_merged_told", 1)

    def test_same_bytes_during_locked_observation_are_retried(self):
        self.local_stop("_read_record_bytes", 2, lambda: self.replace(self.path.read_bytes()))
        self.assertEqual(self.shell("stop-gate"), "")
        self.assertIn("Already told", self.shell("show"))

    def test_pending_reply_stays_expired_after_metadata_only_settlement(self):
        def interleave():
            original = self.path.read_bytes()
            self.settle()
            self.assertNotIn("CONFLICT C1:", self.shell("show", edit=self.touch))
            self.path.write_bytes(original)
            self.assertIn("CONFLICT C1:", self.shell("show").partition("Already told")[0])

        # Disclose both conflicts. The settlement must prune C1 and leave C2 alone.
        self.f.doc["checks"].append({"id": "C2", "kind": "before", "first": "03-20",
                                     "second": "03-12", "refs": ["I3"]})
        self.f.save()
        self.assertEqual(self.shell("stop-gate", fixture.BOTH), "")
        self.local_stop("_remember_told", 1, interleave)
        self.assertIn("C1: FAIL", self.shell("stop-gate"))
        self.assertIn("CONFLICT C2:", self.shell("show").partition("Already told")[2])


if __name__ == "__main__":
    unittest.main()
