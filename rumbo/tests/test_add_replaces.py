import json
import os
import subprocess
import sys
import tempfile
import unittest

import quiet_activity_log  # noqa: F401

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "record.py")


class AddReplacesTest(unittest.TestCase):
    """`add --replaces I1 --replaces I2` replaces both (live run 2026-12-23: only the last was kept,
    with no warning, so a dropped option stayed in force)."""

    def run_cmd(self, folder, *args, quote):
        path = os.path.join(folder, ".rumbo", "record.json")
        return subprocess.run([sys.executable, SCRIPT, *args, "--record", path, "--quote", "-"],
                              input=quote, capture_output=True, text=True, cwd=folder)

    def test_repeated_and_comma_forms_add_up(self):
        with tempfile.TemporaryDirectory() as folder:
            self.run_cmd(folder, "init", "--objective", "Pick", quote="Pick a speaker: option A or option B.")
            self.run_cmd(folder, "add", "--text", "A", "--status", "uncertain", quote="option A")
            self.run_cmd(folder, "add", "--text", "B", "--status", "uncertain", quote="option B")
            done = self.run_cmd(folder, "add", "--text", "neither", "--status", "rejected",
                                "--replaces", "I1", "--replaces", "I2", quote="Pick a speaker")
            self.assertIn("replaces I1, I2", done.stdout)
            done = self.run_cmd(folder, "add", "--text", "again", "--status", "uncertain",
                                "--replaces", "I1, I2", "--replaces", "I2", quote="Pick a speaker")
            self.assertIn("replaces I1, I2", done.stdout)
            with open(os.path.join(folder, ".rumbo", "record.json"), encoding="utf-8") as handle:
                items = json.load(handle)["items"]
            self.assertEqual([item.get("replaces") for item in items], [None, None, ["I1", "I2"], ["I1", "I2"]])


if __name__ == "__main__":
    unittest.main()
