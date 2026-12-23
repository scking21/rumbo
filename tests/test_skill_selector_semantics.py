import copy
import hashlib
import json
import unittest
import test_skill_check_selection as fixtures

class SemanticSelector(unittest.TestCase):
    call=fixtures.Selector.call
    def canonical(self, plan, row):
        frozen=copy.deepcopy(row)
        for codes in frozen['predictions'].values(): codes.sort()
        doc={'project':plan['project'],'basis':plan['basis'],'hypotheses':sorted(plan['hypotheses']),'check':frozen}
        return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    def test_pure_set_permutation_preserves_current_semantic_review(self):
        r=fixtures.check('one',[['b','a'],['c'],['d']]);p,g=fixtures.scenario(r)
        g['prediction_reviews'][0]['map_id']=self.canonical(p,r)
        c,before=self.call(p,g)
        self.assertEqual((c,before['review_candidate']),(0,'one'))
        p['checks'][0]['predictions']['parse'].reverse();p['hypotheses'].reverse()
        c,after=self.call(p,g);self.assertEqual((c,after['review_candidate']),(0,'one'))
    def test_legacy_digest_works_only_for_its_exact_copy(self):
        r=fixtures.check('one',[['b','a'],['c'],['d']]);p,g=fixtures.scenario(r)
        g['prediction_reviews'][0]['map_id']=fixtures.independent_map_id(r) # original v8 exact copy
        self.assertEqual(self.call(p,g)[1]['review_candidate'],'one')
        p['checks'][0]['predictions']['parse'].reverse()
        self.assertIsNone(self.call(p,g)[1]['review_candidate'])
    def test_changes_to_real_observations_route_inputs_or_effort_break_review(self):
        for key in ('id','method','surface','input','cost_units','result','case','multiplicity'):
            r=fixtures.check('one',[['a','b'],['c'],['d']]);p,g=fixtures.scenario(r)
            if key in ('id','method','surface','input'):
                r[key]+='-new';g['eligibility'][0][key]=r[key]
                if key=='id':g['prediction_reviews'][0]['id']=r[key]
            elif key=='cost_units':r[key]+=1
            elif key=='result':r['predictions']['cache']=['e']
            elif key=='case':r['predictions']['cache']=['C']
            else:r['predictions']['cache']=['c','c']
            self.assertIsNone(self.call(p,g)[1]['review_candidate'],key)
    def test_conditional_distinction_is_never_scheduled_or_counted_as_observed(self):
        r=fixtures.check('stages',[['empty-parse','timeout'],['empty-cache','timeout'],['empty-paint','timeout']])
        alike=fixtures.check('reload',[['empty'],['empty'],['empty']]);p,g=fixtures.scenario(r,alike)
        c,out=self.call(p,g);self.assertEqual((c,out['status'],out['review_candidate']),(1,'hold',None));self.assertEqual(out['authorized_starts'],[])
        self.assertEqual(out['held']['reload'],'no-declared-result-separates')
        self.assertEqual(out['conditional_only']['stages'],{'unobserved_possible_eliminations':{'empty-cache':2,'empty-paint':2,'empty-parse':2},'no_reduction_results':['timeout'],'observed':False})
        self.assertNotIn('reload',out['conditional_only'])
    def test_conditional_details_are_withheld_when_authority_or_support_is_missing(self):
        for limit in ('stopped','excluded','prior','unreviewed'):
            r=fixtures.check('stages',[['x','timeout'],['y','timeout'],['z','timeout']]);p,g=fixtures.scenario(r)
            if limit=='stopped':g['stopped']=True
            elif limit=='excluded':g['excluded_surfaces']=['fixture']
            elif limit=='prior':g['history']=[{'basis':'r4','method':'stages','surface':'fixture','input':'rev-a','state':'inconclusive'}]
            else:g['prediction_reviews']=[]
            c,out=self.call(p,g);self.assertEqual(c,1);self.assertEqual(out['conditional_only'],{})
