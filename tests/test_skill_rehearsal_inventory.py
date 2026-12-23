"""Capture Git object identities of all committed files in one explicit subtree. No network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'scripts/rehearsal-overlay/scripts/rehearse.py'
class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name)/'repo';self.repo.mkdir()
        self.git('init','-q'); (self.repo/'feature').mkdir()
        (self.repo/'feature/one').write_text('original')
        (self.repo/'other').write_text('outside')
        self.old=self.commit()
    def git(self,*args):
        return subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','user.name=Fixture','-c','user.email=fixture@invalid.test','-c','commit.gpgsign=false',*args],
                              cwd=self.repo,capture_output=True,text=True,check=True).stdout.strip()
    def commit(self):
        self.git('add','-A');self.git('commit','-q','-m','synthetic input');return self.git('rev-parse','HEAD')
    def run_inventory(self, commit='HEAD', scope='feature'):
        r=subprocess.run([sys.executable,str(CLI),'inventory',str(self.repo),commit,scope,'demo','map-v1'],
                         capture_output=True,text=True)
        self.assertTrue(r.stdout,r.stderr);return r.returncode,json.loads(r.stdout)
    def test_exact_commit_only_and_no_outside_files(self):
        (self.repo/'feature/untracked').write_text('private body should not appear')
        c,obj=self.run_inventory(self.old)
        self.assertEqual(c,0);self.assertEqual(set(obj['assets']),{'feature/one'})
        self.assertNotIn('original',str(obj));self.assertNotIn('untracked',str(obj))
        self.assertTrue(obj['assets']['feature/one'].startswith('100644:blob:'))
    def test_add_rename_mode_and_deletion_visible_in_snapshot(self):
        (self.repo/'feature/one').rename(self.repo/'feature/two');os.chmod(self.repo/'feature/two',0o755)
        (self.repo/'feature/deep').mkdir();(self.repo/'feature/deep/extra').write_text('new')
        new=self.commit(); _,old=self.run_inventory(self.old);code,cur=self.run_inventory(new)
        self.assertEqual(code,0);self.assertEqual(set(cur['assets']),{'feature/two','feature/deep/extra'})
        self.assertTrue(cur['assets']['feature/two'].startswith('100755:blob:'))
        trusted={'project':'demo','basis':'map-v1','assets':old['assets'],'derives':{},'checks':{'contract':['feature/one']}}
        paths=[]
        for n,o in [('trusted',trusted),('current',cur)]:
            path=Path(self.tmp.name)/n;path.write_text(json.dumps(o));paths.append(str(path))
        r=subprocess.run([sys.executable,str(CLI),'recheck',*paths],capture_output=True,text=True)
        self.assertEqual(r.returncode,1);res=json.loads(r.stdout)
        self.assertEqual(res['unmapped'],['feature/deep/extra','feature/two']);self.assertEqual(res['recheck'],['contract'])
    def test_symlink_inventory_observes_link_object_not_target(self):
        (self.repo/'feature/link').symlink_to('../other');new=self.commit()
        c,obj=self.run_inventory(new);self.assertEqual(c,0)
        self.assertTrue(obj['assets']['feature/link'].startswith('120000:blob:'));self.assertNotIn('outside',str(obj))
    def test_matching_declared_inventory_does_not_approve_reuse(self):
        # Simulate the operator omitting a changed file in BOTH supplied snapshots.
        a={"project":"demo","basis":"map-v1","assets":{"feature/one":"a"},"derives":{},"checks":{"unit":["feature/one"]}}
        b={k:a[k] for k in ("project","basis","assets")};paths=[]
        for n,doc in (("a",a),("b",b)):
            p=Path(self.tmp.name)/n;p.write_text(json.dumps(doc));paths.append(str(p))
        r=subprocess.run([sys.executable,str(CLI),"recheck",*paths],capture_output=True,text=True)
        obj=json.loads(r.stdout);self.assertEqual(obj["reuse_decision"],"hold-unverified-coverage")
        self.assertEqual(obj["coverage_verification"],"not-verified")
    def test_invalid_revision_and_scope_never_emit_partial_inventory(self):
        for rev,scope in [('HEAD','feature'),(self.old,'../feature'),(self.old,'feature/*'),(self.old,'/feature'),('f'*40,'feature'),(self.git('rev-parse','HEAD^{tree}'),'feature'),(self.old,'different')]:
            with self.subTest(rev=rev,scope=scope):
                c,obj=self.run_inventory(rev,scope)
                self.assertEqual((c,obj['status']),(2,'invalid'));self.assertNotIn('assets',obj)
