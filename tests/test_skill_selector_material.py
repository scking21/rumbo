import copy,json,hashlib,subprocess,sys,tempfile,unittest
from pathlib import Path
import test_skill_check_selection as fixture

def observation_document(p,g):
    # Synthetic vectors for CLI coverage only. The separate empirical pipeline runner captures its outcomes from code.
    packets=[]
    for r in p['checks']:
        readings=[]
        for h,possible in r['predictions'].items():
            if isinstance(possible,list):
                for i,s in enumerate(possible):
                    readings.append({'run':f"{h}-{i}",'hypothesis':h,'result':s})
        packets.append({'reference':next(x['reference'] for x in g['prediction_reviews'] if x['id']==r['id']),
                        'check':r['id'],'method':r['method'],'surface':r['surface'],'input':r['input'],
                        'kind':'observed','observations':readings})
    return {'version':1,'project':p['project'],'basis':p['basis'],'records':packets}

class EvidenceAndTies(unittest.TestCase):
    def call(self,p,g,m=None,pin=None):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);a=root/'plan';b=root/'guard';a.write_text(json.dumps(p));b.write_text(json.dumps(g))
            command=[sys.executable,'-I','-S',str(fixture.CLI),str(a),str(b)]
            if m is not None:
                c=root/'observed';c.write_text(json.dumps(m))
                command.extend(['--review-file',str(c),'--review-sha256',pin or hashlib.sha256(c.read_bytes()).hexdigest()])
            r=subprocess.run(command,capture_output=True,text=True)
            self.assertTrue(r.stdout,r.stderr);return r.returncode,json.loads(r.stdout)
    def test_an_opaque_string_and_a_matrix_hash_are_not_substantive_review(self):
        p,g=fixture.scenario(fixture.check('one',[['p'],['c'],['r']]))
        c,r=self.call(p,g)
        self.assertEqual((c,r['review_candidate']),(1,None))
        self.assertEqual(r['authorized_starts'],[]);self.assertIsNone(r['trusted_recommendation'])
    def test_matching_reference_with_wrong_or_incomplete_material_does_not_nominate(self):
        for issue in ('foreign-project','stale-basis','wrong-input','other-check','different-condition','observations-missing','new-unpredicted-code','wrong-method','superseded','duplicate-run','duplicate-record','irrelevant-ref','footer-only'):
            p,g=fixture.scenario(fixture.check('one',[['p'],['c'],['r']]))
            m=observation_document(p,g);record=m['records'][0]
            if issue=='foreign-project':m['project']='other'
            elif issue=='stale-basis':m['basis']='old'
            elif issue=='wrong-input':record['input']='older'
            elif issue=='other-check':record['check']='other'
            elif issue=='different-condition':record['surface']='other'
            elif issue=='wrong-method':record['method']='other'
            elif issue=='observations-missing':record['observations'].pop()
            elif issue=='new-unpredicted-code':record['observations'][0]['result']='new'
            elif issue=='superseded':record['kind']='superseded'
            elif issue=='duplicate-run':record['observations'][1]['run']=record['observations'][0]['run']
            elif issue=='duplicate-record':m['records']*=2
            elif issue=='footer-only':m['records']=[];m['footer']=record['reference']
            else:record['reference']='different receipt'
            c,r=self.call(p,g,m);self.assertNotEqual(c,0,issue);self.assertIsNone(r.get('review_candidate'),issue)
    def test_positive_and_wrong_independent_pin(self):
        p,g=fixture.scenario(fixture.check('one',[['p'],['c'],['r']]))
        m=observation_document(p,g);c,r=self.call(p,g,m)
        self.assertEqual((c,r['review_candidate']),(0,'one'));self.assertIsNone(r['trusted_recommendation'])
        self.assertEqual(r['material_evidence']['one'],'exact-observed-class-coverage');self.assertEqual(r['authorized_starts'],[])
        c,r=self.call(p,g,m,'f'*64);self.assertEqual(c,2);self.assertEqual(r['authorized_starts'],[])
    def test_distinct_tied_partitions_are_material_tradeoffs_not_names_to_sort(self):
        a=fixture.check('aaa',[['a'],['b'],['b']]);b=fixture.check('zzz',[['a'],['a'],['b']])
        p,g=fixture.scenario(a,b);mat=observation_document(p,g);c,r=self.call(p,g,mat)
        self.assertEqual((c,r['review_candidate']),(1,None))
        self.assertEqual(set(r['tradeoff_options']),{'aaa','zzz'})
        self.assertNotEqual(r['tradeoff_options']['aaa'],r['tradeoff_options']['zzz'])
        self.assertEqual(r['authorized_starts'],[])
    def test_equivalent_partitions_on_same_surface_can_keep_stable_tie_break(self):
        a=fixture.check('aaa',[['first'],['second'],['second']]);b=fixture.check('zzz',[['2'],['1'],['1']])
        p,g=fixture.scenario(a,b);c,r=self.call(p,g,observation_document(p,g))
        self.assertEqual((c,r['review_candidate']),(0,'aaa'));self.assertEqual(r['tradeoff_options'],{})
    def test_different_surfaces_are_not_interchangeable_at_equal_score(self):
        a=fixture.check('aaa',[['a'],['b'],['b']],surface='saved-output')
        b=fixture.check('zzz',[['2'],['1'],['1']],surface='staged-preview')
        p,g=fixture.scenario(a,b);c,r=self.call(p,g,observation_document(p,g))
        self.assertEqual((c,r['review_candidate']),(1,None));self.assertEqual(set(r['tradeoff_options']),{'aaa','zzz'})
    def test_display_only_tie_lists_every_top_equivalent_and_excludes_held(self):
        # Scores and surviving hypothesis groups agree despite different observations,
        # ordering and methods. This says nothing about real-world interchangeability.
        for reverse in (False, True):
            rows = [
                fixture.check('zeta',[['up','north'],['down'],['down']]),
                fixture.check('alpha',[['west','east'],['south'],['south']]),
                fixture.check('mu',[['west','east'],['south'],['south']]),
                fixture.check('0-stale',[['p'],['q'],['q']]),
                fixture.check('1-denied',[['p'],['q'],['q']]),
                fixture.check('2-expensive',[['p'],['q'],['q']],cost=3),
            ]
            if reverse:
                rows.reverse()
                for row in rows:
                    for codes in row['predictions'].values(): codes.reverse()
            p,g=fixture.scenario(*rows)
            next(x for x in g['eligibility'] if x['id']=='1-denied')['state']='denied'
            next(x for x in g['prediction_reviews'] if x['id']=='0-stale')['state']='stale'
            c,r=self.call(p,g,observation_document(p,g))
            self.assertEqual((c,r['review_candidate']),(0,'alpha'))
            self.assertEqual(r.get('display_tie_break'),{
                'basis':'same-score-surface-and-possible-remaining-groups',
                'rule':'administrative-stable-id-only',
                'equivalent_check_ids':['alpha','mu','zeta']})
            self.assertEqual((r['authorized_starts'],r['trusted_recommendation'],r['diagnosis_verified']),([],None,False))

    def test_no_display_tie_metadata_for_hold_unique_or_incomparable(self):
        a=fixture.check('a',[['p'],['q'],['q']])
        for rows,stopped,expected in [
            ((a,),False,'a'),((a,),True,None),
            ((a,fixture.check('b',[['p'],['p'],['q']])),False,None),
            ((a,fixture.check('b',[['p'],['q'],['q']],surface='elsewhere')),False,None),
        ]:
            p,g=fixture.scenario(*rows);g['stopped']=stopped
            c,r=self.call(p,g,observation_document(p,g))
            self.assertEqual((c,r['review_candidate']),(int(expected is None),expected))
            self.assertNotIn('display_tie_break',r)
            self.assertEqual(r['authorized_starts'],[])
