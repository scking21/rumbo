import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from scripts.package_local_rehearsals import build, payload
from scripts.package_rehearsal_overlay import ALL_FILES
from scripts.package_release import build_local, build_source

ROOT = Path(__file__).resolve().parents[1]


class CompletePlugin(unittest.TestCase):
    def test_isolated_entrypoint_stock_parity_and_skill_helpers(self):
        with tempfile.TemporaryDirectory() as t:
            stages = Path(t)
            stock, selected = stages/"stock.zip", stages/"selected.zip"
            build_local(ROOT, stock)
            args = [sys.executable, "-I", "-S", "-B", str(ROOT/"scripts/package_local_rehearsals.py"),
                    "--output", str(selected)]
            first = subprocess.run(args,capture_output=True,text=True,check=True,cwd=t)
            receipt = json.loads(first.stdout)
            self.assertFalse(receipt["installed"]); self.assertFalse(receipt["uploaded"])
            self.assertEqual(build(ROOT, selected), (receipt["sha256"], receipt["version"]))
            a, b = payload(stock), payload(selected)
            self.assertEqual(set(b)-set(a), ALL_FILES)
            self.assertFalse(set(a)-set(b))
            manifests = {".codex-plugin/plugin.json", "plugin.json"}
            self.assertEqual({n for n in a if a[n] != b[n]}, manifests)
            for n in manifests:
                av, bv = json.loads(a[n]), json.loads(b[n])
                self.assertEqual(bv["version"], av["version"] + "+rehearsals.1")
                self.assertEqual(bv["version"], receipt["version"])
            for n in ALL_FILES:
                self.assertEqual(b[n], (ROOT/"scripts/rehearsal-overlay"/n).read_bytes())
            with zipfile.ZipFile(selected) as arc:
                arc.extractall(stages/"selected")
            for name in ("rehearse.py", "select_check.py"):
                r = subprocess.run([sys.executable, "-I", "-S", "-B", str(stages/"selected"/"rumbo"/"scripts"/name),"--help"],
                                   cwd=t, text=True,capture_output=True,check=True)
                self.assertIn("usage:", r.stdout.lower())

    def test_source_distribution_rebuilds_exact_complete_artifact(self):
        with tempfile.TemporaryDirectory() as t:
            stages = Path(t)
            expected, _ = build(ROOT, stages/"original.zip")
            archive = stages/"source.zip"
            build_source(ROOT, archive)
            with zipfile.ZipFile(archive) as z:
                z.extractall(stages/"source")
            root = next((stages/"source").iterdir())
            result = subprocess.run([sys.executable, "-I", "-S", "-B", str(root/"scripts/package_local_rehearsals.py"),
                                     "--output", str(stages/"rebuilt.zip")], text=True,capture_output=True,check=True,cwd=t)
            self.assertEqual(json.loads(result.stdout)["sha256"], expected)
            self.assertEqual((stages/"original.zip").read_bytes(), (stages/"rebuilt.zip").read_bytes())
