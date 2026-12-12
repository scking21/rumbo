"""Project isolation of the Stop bound using the actual shell hook launchers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "tests"))
import test_told_scope as fixture


class ProjectCapTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.ToldScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        for name in ("A", "B", "C"):
            self.save(name, fixture.sample())

    def save(self, name, doc):
        path = self.f.root / name / ".rumbo" / "record.json"
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(doc))

    def hook(self, project, reply=fixture.SILENT, chained=False, command="stop-gate"):
        work = self.f.root / project
        env = dict(os.environ, RUMBO_STATE_DIR=str(self.f.state), CLAUDE_PLUGIN_ROOT=str(PLUGIN),
                   CLAUDE_PROJECT_DIR=str(work), PYTHONDONTWRITEBYTECODE="1")
        payload = dict(prompt="Next", session_id="s", last_assistant_message=reply,
                       stop_hook_active=chained, transcript_path=str(self.f.transcript))
        run = subprocess.run(["/bin/sh", str(PLUGIN / "scripts" / (command + ".sh"))],
                             cwd=work, env=env, input=json.dumps(payload), capture_output=True,
                             text=True, timeout=10)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertNotIn("GATE_ERROR", run.stdout)
        self.assertNotIn("UNVERIFIED", run.stdout)
        if command == "show":
            return run.stdout
        if not run.stdout:
            return "allow"
        reason = json.loads(run.stdout)["reason"]
        if "unchanged since the last block" in reason:
            return "short"
        self.assertIn("C1: FAIL", reason)
        return "full"

    def spend(self):
        self.assertEqual([self.hook("A") for _ in range(4)], ["full", "short", "short", "allow"])

    def test_switch_after_three_unchanged_blocks(self):
        sequence = [self.hook(name) for name in "AAAABABA"]
        self.assertEqual(sequence, ["full", "short", "short", "allow", "full", "allow", "allow", "allow"])

    def test_other_projects_disclosure_preserves_history(self):
        self.spend()
        self.assertEqual(self.hook("B", fixture.DISCLOSE), "allow")
        self.assertEqual(self.hook("A"), "allow")
        self.assertIn("Already told the user", self.hook("B", command="show"))
        self.assertNotIn("Already told the user", self.hook("A", command="show"))

    def test_genuinely_changed_scope_gets_exactly_one_new_block(self):
        self.spend()
        self.assertEqual(self.hook("B"), "full")
        doc = fixture.sample()
        doc["checks"][0]["refs"] = ["I2"]
        self.save("A", doc)
        self.assertEqual(self.hook("A", chained=True), "allow")
        self.assertEqual(self.hook("A"), "full")
        self.assertEqual([self.hook(k) for k in "BABAA"], ["allow"] * 5)
        marker, = self.f.state.glob("*.blocks")
        self.assertEqual(marker.read_text(), "3")

    def test_the_first_three_blocks_are_shared(self):
        self.assertEqual([self.hook(k) for k in "ABCABC"], ["full"] * 3 + ["allow"] * 3)
        marker, = self.f.state.glob("*.blocks")
        self.assertEqual(marker.read_text(), "3")

    def test_show_alone_does_not_spend_another_records_block(self):
        self.spend()
        self.assertIn("CONFLICT C1:", self.hook("B", command="show"))
        self.assertEqual(self.hook("A"), "allow")
        self.assertEqual(self.hook("B"), "full")
        self.assertEqual(self.hook("B"), "allow")


if __name__ == "__main__":
    unittest.main()
