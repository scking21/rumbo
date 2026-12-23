"""Review diagnostics never establish authority, acceptance, origin, or an instruction to rerun."""
import copy
import test_skill_rehearsals as fixtures
from test_skill_rehearsals import HOST, GRAPH, CURRENT
import unittest

class HandoffDiagnostics(unittest.TestCase):
    run_case=fixtures.RehearsalTests.run_case
    def test_one_absent_evidence_field_does_not_hide_other_rows(self):
        b=copy.deepcopy(HOST); del b["outcomes"][1]["evidence"]
        code,r=self.run_case("handoff",HOST,b)
        self.assertEqual((code,r["status"]),(2,"invalid"))
        self.assertEqual(r["diagnostics"],[{"side":"receiver","outcome":"check-db","field":"evidence","code":"absent"}])
        self.assertEqual(r["matching_declared_outcomes"],["check-ui"])
        self.assertEqual(r["origin_verification"],"not-verified")
    def test_each_incomplete_evidence_shape_is_typed_and_held(self):
        for bad,code_type in ((None,"not-list"),([""],"invalid-reference"),(["receipt","receipt"],"duplicate-reference"),([],"required-for-verified")):
            for side in ("coordinator","receiver"):
                with self.subTest(bad=bad,side=side):
                    a=copy.deepcopy(HOST);a["outcomes"][1].update(state="verified")
                    b=copy.deepcopy(a); target=a if side=="coordinator" else b;target["outcomes"][1]["evidence"]=bad
                    code,r=self.run_case("handoff",a,b)
                    self.assertEqual(code,2);self.assertEqual(r["diagnostics"][0]["code"],code_type)
                    self.assertEqual(r["diagnostics"][0]["side"],side)
                    self.assertNotIn("check-db",r["matching_declared_outcomes"])
    def test_typed_defect_and_sibling_owner_change_are_both_visible(self):
        b=copy.deepcopy(HOST);b["outcomes"][0]["owner"]="different-worker"
        del b["outcomes"][1]["evidence"]
        code,r=self.run_case("handoff",HOST,b)
        self.assertEqual(code,2);self.assertEqual(r["matching_declared_outcomes"],[])
        self.assertIn({"outcome":"check-ui","field":"owner"},r["differences"])
    def test_wrong_project_does_not_claim_recoverable_matches(self):
        b=copy.deepcopy(HOST);b["project"]="foreign";del b["outcomes"][1]["evidence"]
        code,r=self.run_case("handoff",HOST,b)
        self.assertEqual(code,2);self.assertEqual(r["matching_declared_outcomes"],[])
    def test_recheck_is_receipt_review_only_not_an_execution_decision(self):
        b=copy.deepcopy(CURRENT);b["assets"]["schema"]="new"
        code,r=self.run_case("recheck",GRAPH,b)
        self.assertEqual(code,0);self.assertTrue(r["recheck"])
        self.assertEqual(r["receipt_reconciliation"],"check-current-accepted-evidence-first")
        self.assertEqual(r["authorized_starts"],[])
