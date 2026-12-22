import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/'scripts/rehearsal-overlay/scripts/select_check.py'
H=['parse','cache','paint']
def check(i,rows,cost=2,surface='fixture',method=None,version='rev-a'):
    return {'id':i,'method':method or i,'surface':surface,'input':version,'cost_units':cost,'predictions':dict(zip(H,rows))}
def independent_map_id(row):
    # Bind the exact JSON (not an authorization or attestation). Digest matches a reviewer's original copy.
    doc={"project":"demo","basis":"r4","hypotheses":sorted(H),"check":row}
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
class GuardFixture(dict):
    pass

def scenario(*checks):
    pair=({'project':'demo','basis':'r4','hypotheses':H,'checks':list(checks)},
            {'project':'demo','basis':'r4','stopped':False,'excluded_surfaces':[],
             'eligibility':[{**{k:r[k] for k in ('id','method','surface','input')},'state':'permitted','reference':'reviewed-scope'} for r in checks],
             'prediction_reviews':[{'id':r['id'],'map_id':independent_map_id(r),'state':'reviewed','reference':'synthetic-matrix-source'} for r in checks],'history':[]})
    guard=GuardFixture(pair[1]); packets=[]
    for r in checks:
        readings=[{"run":h+":"+str(i),"hypothesis":h,"result":s} for h,possible in r['predictions'].items() if isinstance(possible,list) for i,s in enumerate(possible)]
        packets.append({"reference":"synthetic-matrix-source","check":r['id'],"method":r['method'],"surface":r['surface'],"input":r['input'],"kind":"observed","observations":readings})
    guard.frozen_material=copy.deepcopy({"version":1,"project":"demo","basis":"r4","records":packets})
    return pair[0],guard

class Selector(unittest.TestCase):
    def call(self,a,b):
        with tempfile.TemporaryDirectory() as temp:
            paths=[]
            for n,v in [('plan',a),('scope',b)]:
                p=Path(temp)/n;p.write_text(json.dumps(v));paths.append(str(p))
            receipt=Path(temp)/'material';receipt.write_text(json.dumps(b.frozen_material))
            r=subprocess.run([sys.executable,'-I','-S',str(CLI),*paths,'--review-file',str(receipt),'--review-sha256',hashlib.sha256(receipt.read_bytes()).hexdigest()],capture_output=True,text=True)
            self.assertTrue(r.stdout,r.stderr);return r.returncode,json.loads(r.stdout)
    def test_prefers_guaranteed_separation_before_cost(self):
        poor=check('generic',[['bad'],['bad'],['ok']],1)
        direct=check('stages',[['missing'],['stale'],['present']],4)
        c,r=self.call(*scenario(poor,direct));self.assertEqual(c,0);self.assertEqual(r['review_candidate'],'stages')
        self.assertEqual(r['scores']['stages']['worst_remaining'],1)
        self.assertEqual(r['authorized_starts'],[]);self.assertFalse(r['diagnosis_verified'])
    def test_low_cost_tie_break_and_stable_order(self):
        r=[['bad'],['ok'],['ok']]
        a,b=scenario(check('z',r,3),check('k',r,2),check('a',r,2))
        self.assertEqual(self.call(a,b)[1]['review_candidate'],'a')
        a['checks'].reverse();self.assertEqual(self.call(a,b)[1]['review_candidate'],'a')
    def test_incomplete_or_nondistinguishing_checks_never_win(self):
        for rows in ([[None],['x'],['y']],[[''],['x'],['y']],[['unknown'],['x'],['y']],[[],['x'],['y']],[['same'],['same'],['same']],[['x','ambiguous'],['y','ambiguous'],['z','ambiguous']]):
            a,b=scenario(check('bad',rows));c,r=self.call(a,b)
            self.assertEqual((c,r['review_candidate']),(1,None));self.assertEqual(r['authorized_starts'],[])
        a,b=scenario(check('missing',[['a'],['b']]))
        self.assertEqual(self.call(a,b)[1]['held']['missing'],'incomplete-predictions')
    def test_inconclusive_same_basis_not_revived_under_a_new_name(self):
        old=check('renamed-step',[['a'],['b'],['c']],1,method='compare-stages')
        fresh=check('new-fixture',[['ok'],['bad'],['ok']],2,method='new-input')
        a,b=scenario(old,fresh)
        b['history']=[{'basis':'r4','method':'compare-stages','surface':'fixture','input':'rev-a','state':'inconclusive'}]
        _,r=self.call(a,b);self.assertEqual(r['review_candidate'],'new-fixture');self.assertEqual(r['held']['renamed-step'],'same-observation-already-attempted')
    def test_changed_inputs_need_fresh_matching_permission(self):
        old=check('look',[['a'],['b'],['c']],version='rev-b')
        a,b=scenario(old);b['history']=[{'basis':'r4','method':'look','surface':'fixture','input':'rev-a','state':'observed'}]
        self.assertEqual(self.call(a,b)[1]['review_candidate'],'look')
        b['eligibility'][0]['input']='rev-a'
        self.assertEqual(self.call(a,b)[1]['held']['look'],'no-exact-scope-evidence')
    def test_denied_surface_and_terminal_stop_are_not_overridden(self):
        a,b=scenario(check('device',[['a'],['b'],['c']],surface='handset'),check('local',[['a'],['b'],['b']]))
        b['excluded_surfaces']=['handset'];self.assertEqual(self.call(a,b)[1]['review_candidate'],'local')
        b['stopped']=True;c,r=self.call(a,b);self.assertEqual((c,r['review_candidate']),(1,None));self.assertEqual(r['authorized_starts'],[])
    def test_ambiguous_permission_denied_and_unknown_scope_are_holds(self):
        for state in ('denied','unknown','duplicate','missing'):
            a,b=scenario(check('one',[['a'],['b'],['c']]))
            if state=='missing':b['eligibility']=[]
            elif state=='duplicate':b['eligibility'].append({**b['eligibility'][0],'state':'denied'})
            else:b['eligibility'][0]['state']=state
            self.assertEqual(self.call(a,b)[0],1)
    def test_prior_not_started_is_not_mislabeled_as_testing(self):
        a,b=scenario(check('qa',[['a'],['b'],['c']]))
        b['history']=[{'basis':'r4','method':'qa','surface':'fixture','input':'rev-a','state':'not-started'}]
        self.assertEqual(self.call(a,b)[1]['review_candidate'],'qa')
    def test_foreign_context_or_duplicate_hypotheses_are_invalid(self):
        for change in ('project','basis','hypotheses'):
            a,b=scenario(check('one',[['a'],['b'],['c']]))
            if change=='hypotheses':a['hypotheses']=['parse','parse']
            else:b[change]='else'
            c,r=self.call(a,b);self.assertEqual((c,r['status']),(2,'invalid'))
    def test_equal_cost_tie_uses_fully_separated_pairs(self):
        # Both have worst remainder 2. With two separate singleton groups sharing one bucket,
        # A has two fully separated pairs; B has one.
        a=check('z-more-pairs',[['1'],['1'],['2']])
        b=check('a-less-pairs',[['1'],['1','2'],['2']])
        c,r=self.call(*scenario(a,b));self.assertEqual(c,0);self.assertEqual(r['review_candidate'],'z-more-pairs')
        self.assertEqual(r['scores']['z-more-pairs']['fully_separated_pairs'],2)
        self.assertEqual(r['scores']['a-less-pairs']['fully_separated_pairs'],1)
    def test_all_unknown_permissions_dont_become_a_request_to_act(self):
        a,b=scenario(check('one',[['a'],['b'],['c']]))
        b['eligibility'][0]['state']='unknown';c,r=self.call(a,b)
        self.assertEqual((c,r['review_candidate'],r['authorized_starts']),(1,None,[]))
    def test_unreviewed_stale_or_substituted_map_never_wins(self):
        for kind in ('absent','stale','speculative','replaced-prediction','duplicate','blank-source'):
            a,b=scenario(check('one',[['a'],['b'],['c']]))
            if kind=='absent':b.pop('prediction_reviews')
            elif kind=='replaced-prediction':a['checks'][0]['predictions']['paint']=['different']
            elif kind=='duplicate':b['prediction_reviews']*=2
            elif kind=='blank-source':b['prediction_reviews'][0]['reference']=''
            else:b['prediction_reviews'][0]['state']=kind
            c,r=self.call(a,b);self.assertEqual((c,r['review_candidate']),(1,None),kind)
            self.assertIn('prediction',r['held']['one'])
    def test_fingerprint_mode_does_not_review_or_authorize(self):
        p,_=scenario(check('one',[['a'],['b'],['c']]))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'plan';path.write_text(json.dumps(p))
            r=subprocess.run([sys.executable,'-I','-S',str(CLI),'--map-ids',str(path)],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);v=json.loads(r.stdout)
        self.assertEqual(v['map_ids']['one'],independent_map_id(p['checks'][0]))
        self.assertFalse(v['review_verified']);self.assertEqual(v['authorized_starts'],[])
    def test_blank_prediction_check_does_not_block_independent_work(self):
        a,b=scenario(check('bad',[[],[],[]]),check('good',[['a'],['b'],['c']]))
        c,r=self.call(a,b);self.assertEqual(c,0);self.assertEqual(r['held']['bad'],'incomplete-predictions')
        self.assertEqual(r['review_candidate'],'good')
