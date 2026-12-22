"""Distribution boundaries: only local profile may include the rehearsal helpers."""
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from scripts.package_release import read_plugin
from scripts.package_rehearsal_overlay import build_overlay

ROOT=Path(__file__).resolve().parents[1]
FILES={'scripts/rehearse.py', 'skills/rehearse-reader-handoff/SKILL.md','skills/review-change-impact/SKILL.md'}
class RehearsalPackagingTests(unittest.TestCase):
    def test_local_archive_exact_bytes_and_runnable(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'local.zip';build_overlay(ROOT/'scripts/rehearsal-overlay',target)
            with zipfile.ZipFile(target) as z:
                for path in FILES:
                    self.assertEqual(z.read('rumbo/'+path),(ROOT/'scripts/rehearsal-overlay'/path).read_bytes())
                z.extractall(d)
            result=subprocess.run([sys.executable,'-I','-S','scripts/rehearse.py','--help'],
                cwd=Path(d)/'rumbo',capture_output=True,text=True,check=True)
            self.assertIn('handoff,recheck',result.stdout)
    def test_remote_and_sites_profiles_keep_no_local_rehearsals(self):
        for profile in ('sites','hosted'):
            self.assertFalse(FILES & read_plugin(ROOT,profile).keys())
