"""The Claude Code plugin's upload file: the same commit gives the same bytes, and it holds a working plugin."""
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.package_claude_plugin import ROOT, build, plugin_files, version


class ClaudePluginZipTests(unittest.TestCase):
    def test_same_commit_same_bytes(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            first, digest = build(one)
            second, again = build(two)
            self.assertEqual(os.path.basename(first), "rumbo-claude-plugin-%s.zip" % version())
            self.assertEqual(digest, again)
            self.assertEqual(Path(first).read_bytes(), Path(second).read_bytes())
            self.assertEqual(hashlib.sha256(Path(first).read_bytes()).hexdigest(), digest)

    def test_the_plugin_is_at_the_top_and_its_hooks_run_from_the_zip(self):
        with tempfile.TemporaryDirectory() as temp:
            path, _digest = build(temp)
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                self.assertEqual(names, sorted(names))
                self.assertFalse([name for name in names if "__pycache__" in name or name.endswith(".pyc")])
                manifest = json.loads(archive.read(".claude-plugin/plugin.json"))
                self.assertEqual((manifest["name"], manifest["version"]), ("rumbo", version()))
                hooks = json.loads(archive.read("hooks/hooks.json"))["hooks"]
                for groups in hooks.values():
                    for group in groups:
                        for hook in group["hooks"]:
                            script = hook["command"].split("/", 1)[1]
                            info = archive.getinfo(script)
                            self.assertTrue((info.external_attr >> 16) & stat.S_IXUSR, script)
                folder = os.path.join(temp, "plugin")
                archive.extractall(folder)
            for name in names:  # zipfile drops modes on extract; set them as an installer would
                mode = zipfile.ZipFile(path).getinfo(name).external_attr >> 16
                os.chmod(os.path.join(folder, name), mode & 0o777)
            project = os.path.join(temp, "project")
            os.makedirs(project)
            env = {key: value for key, value in os.environ.items()
                   if key not in ("CLAUDE_CODE_REMOTE", "RUMBO_KEEP_DIR", "PYTHONPATH", "PYTHONHOME")}
            env.update(CLAUDE_PLUGIN_ROOT=folder, CLAUDE_PROJECT_DIR=project, RUMBO_STATE_DIR=os.path.join(temp, "state"))
            for event in ("UserPromptSubmit", "Stop"):
                for hook in hooks[event][0]["hooks"]:
                    done = subprocess.run(["/bin/sh", "-c", hook["command"]], input="{}", text=True, capture_output=True,
                                          cwd=project, env=env, timeout=30)
                    self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""), hook["command"])

    def test_it_holds_what_git_tracks_under_the_plugin_folder(self):
        listed = subprocess.run(["git", "-C", ROOT, "ls-files", "--", "rumbo"], capture_output=True, text=True)
        if listed.returncode:
            self.skipTest("not a git checkout")
        tracked = sorted(name[len("rumbo/"):] for name in listed.stdout.splitlines()
                         if os.path.isfile(os.path.join(ROOT, name)))
        self.assertEqual(plugin_files(), tracked)

    def test_the_command_prints_the_path_and_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            done = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "scripts", "package_claude_plugin.py"),
                                   "--out", temp], capture_output=True, text=True, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            path, digest = done.stdout.splitlines()
            self.assertTrue(os.path.isfile(path))
            self.assertEqual(digest, "sha256 " + hashlib.sha256(Path(path).read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
