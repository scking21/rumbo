import hashlib,json,os,subprocess,sys,tempfile,time,unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/'openai-plugin/rumbo-codex-runner/scripts/finalize.py'
sha=lambda b:hashlib.sha256(b).hexdigest()
class Cleanup(unittest.TestCase):
 def setUp(self):
  td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.root=Path(td.name).resolve();self.meta=self.root/'.rumbo-cleanup'
  self.meta.mkdir(mode=0o700);(self.meta/'disposable').mkdir();(self.meta/'retained').mkdir()
  target=self.meta/'disposable/rehearsal.txt';target.write_bytes(b'synthetic disposable artifact')
  self.shared={'owner':'fixture','run':'r1','revision':'rev1','resource':'disposable/rehearsal.txt','resource_sha256':sha(target.read_bytes())}
  now=int(time.time());self.now=now
  self.evidence={**self.shared,'status':'verified','check':'artifact-readback'}
  self.state={**self.shared,'phase':'finished','ownership':'exclusive','cleanup':'pending','checked_at':now}
  self.man={**self.shared,'schema':1,'evidence':'retained/proof.json','approved_for':'eligibility_only','issued_at':now-2,'expires_at':now+180}
  self.commit()
 def commit(self):
  def write(p,x):
   b=(json.dumps(x,sort_keys=True)+'\n').encode();p.write_bytes(b);return sha(b)
  self.man['evidence_sha256']=write(self.meta/'retained/proof.json',self.evidence)
  self.man['state_sha256']=write(self.meta/'state.json',self.state);self.pin=write(self.meta/'manifest.json',self.man)
 def invoke(self,extra=()):
  q=subprocess.run([sys.executable,'-I','-B',str(SCRIPT),'cleanup','--root',str(self.root),'--pin',self.pin,'--owner','fixture','--run','r1',*extra],capture_output=True,text=True)
  self.assertTrue(q.stdout.startswith('{'),q.stderr);out=json.loads(q.stdout);self.assertFalse(out['deletion_authorized']);self.assertFalse(out['deleted']);return q.returncode,out
 def test_valid_no_mutations_or_duplicate_cleanup(self):
  before={p:p.read_bytes() for p in self.meta.rglob('*') if p.is_file()}
  rc,out=self.invoke();self.assertEqual(rc,0);self.assertEqual(out['status'],'eligible_for_separate_action');self.assertEqual(self.invoke()[1],out)
  self.assertEqual(before,{p:p.read_bytes() for p in self.meta.rglob('*') if p.is_file()})
  self.state['cleanup']='completed';self.commit();self.assertEqual(self.invoke()[0],1)
 def test_reject_active_shared_stale_wrong_owner_and_wrong_target(self):
  for field,val in [('phase','active'),('ownership','shared'),('checked_at',self.now-901),('owner','other'),('resource','../user.txt'),('cleanup','in_progress')]:
   with self.subTest(field=field):
    v=self.state[field];self.state[field]=val;self.commit();self.assertEqual(self.invoke()[0],1);self.state[field]=v
  self.man['resource']='../private';self.commit();self.assertEqual(self.invoke()[0],1)
 def test_symlink_hardlink_evidence_and_tampering(self):
  outside=self.root/'untouched';outside.write_bytes(b'do not read me')
  obj=self.meta/'disposable/rehearsal.txt';obj.unlink();obj.symlink_to(outside);self.assertEqual(self.invoke()[0],1);obj.unlink();os.link(outside,obj);self.assertEqual(self.invoke()[0],1)
  obj.unlink();obj.write_bytes(b'synthetic disposable artifact')
  (self.meta/'retained/proof.json').unlink();self.assertEqual(self.invoke()[0],1);self.commit()
  (self.meta/'state.json').write_text('{}');self.assertEqual(self.invoke()[0],1);self.commit()
  (self.meta/'manifest.json').write_text('{}');self.assertEqual(self.invoke()[0],1);self.assertEqual(outside.read_bytes(),b'do not read me')
 def test_expired_scope_and_evidence_status(self):
  self.man['expires_at']=self.now-1;self.commit();self.assertEqual(self.invoke()[0],1)
  self.man['expires_at']=self.now+90;self.evidence['status']='waiting';self.commit();self.assertEqual(self.invoke()[0],1)
if __name__=='__main__':unittest.main()
