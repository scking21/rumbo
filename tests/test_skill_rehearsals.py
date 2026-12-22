"""Offline synthetic decision fixtures. No release, model compliance or provider claims."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/rehearsal-overlay/scripts/rehearse.py"
HOST = {"project": "demo", "revision": "r7", "target": "candidate-A", "location": "cloud",
        "operator": "worker-2", "excluded": ["device", "service"],
        "outcomes": [{"id":"check-ui","state":"open","owner":"worker-2","next":"run-ui","evidence":[]},
                     {"id":"check-db","state":"blocked","owner":"worker-1","next":"wait-fixture","evidence":["receipt-1"]}]}
GRAPH = {"project":"demo", "basis":"r7", "assets":{"schema":"a", "data":"b", "ui":"c", "theme":"d"},
         "derives":{"data":["schema"], "ui":["data"]},
         "checks":{"db":["data"], "screen":["ui","theme"], "colors":["theme"]}}
CURRENT = {"project":"demo", "basis":"r7", "assets": GRAPH["assets"].copy()}

class RehearsalTests(unittest.TestCase):
    def run_case(self, mode, a, b):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for name, v in (("trusted.json", a), ("observed.json", b)):
                p = Path(tmp)/name
                p.write_text(v if isinstance(v, str) else json.dumps(v), encoding="utf-8")
                files.append(str(p))
            r = subprocess.run([sys.executable, str(CLI), mode, *files], capture_output=True, text=True, timeout=5)
            self.assertTrue(r.stdout, r.stderr)
            return r.returncode, json.loads(r.stdout)
    def test_same_file_or_hard_link_is_not_independent_readback(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            orig=Path(tmp)/"record"; alias=Path(tmp)/"other"
            orig.write_text(json.dumps(HOST)); os.link(orig,alias)
            symlink=Path(tmp)/"alias"; symlink.symlink_to(orig)
            for observed in (orig,alias,symlink):
                with self.subTest(alias=(orig!=observed)):
                    r=subprocess.run([sys.executable,str(CLI),"handoff",str(orig),str(observed)],capture_output=True,text=True)
                    self.assertEqual((r.returncode,json.loads(r.stdout)["status"]),(2,"invalid"))
    def test_independently_saved_equal_values_and_repacked_copy_neither_prove_origin(self):
        fromfile=json.dumps(HOST)
        for observed in (json.loads(fromfile),json.dumps(json.loads(fromfile),indent=2),fromfile):
            code,res=self.run_case("handoff",HOST,observed)
            self.assertEqual((code,res["status"],res["origin_verification"]),(0,"readback-matches","not-verified"))
    def test_handoff_equal_different_order(self):
        b=copy.deepcopy(HOST); b["outcomes"].reverse(); b["excluded"].reverse()
        code,res=self.run_case("handoff",HOST,b)
        self.assertEqual((code,res["status"]), (0,"readback-matches"))
    def test_handoff_scope_owner_state_evidence_are_not_interchangeable(self):
        for mutate in (lambda b: b.update(project="other"),lambda b:b.update(revision="r6"),
                       lambda b:b.update(operator="w0"),lambda b:b.update(excluded=["device"]),
                       lambda b:b["outcomes"].pop(),lambda b:b["outcomes"][1].update(owner="worker-2"),
                       lambda b:b["outcomes"][1].update(state="verified"),lambda b:b["outcomes"][1].update(evidence=[])):
            with self.subTest(mutate=mutate):
                b=copy.deepcopy(HOST); mutate(b); code,res=self.run_case("handoff",HOST,b)
                self.assertEqual((code,res["status"]), (1,"readback-differs")); self.assertTrue(res["differences"])
    def test_handoff_duplicate_outcomes_rejected(self):
        b=copy.deepcopy(HOST); b["outcomes"].append(b["outcomes"][0])
        self.assertEqual(self.run_case("handoff",HOST,b)[0],2)
    def test_handoff_empty_verified_evidence_rejected_even_if_both_identical(self):
        b=copy.deepcopy(HOST);b["outcomes"][0].update(state="verified")
        self.assertEqual(self.run_case("handoff",b,b)[0],2)
    def test_changed_transitive_basis_and_unaffected(self):
        b=copy.deepcopy(CURRENT);b["assets"]["schema"]="a2"
        code,res=self.run_case("recheck",GRAPH,b)
        self.assertEqual(code,0);self.assertEqual(res["recheck"],["db","screen"])
        self.assertEqual(res["unchanged_declared_basis"],["colors"])
    def test_new_asset_needs_mapping_no_reuse(self):
        b=copy.deepcopy(CURRENT);b["assets"]["offline"]="e"
        code,res=self.run_case("recheck",GRAPH,b)
        self.assertEqual(code,1);self.assertEqual(res["unmapped"],["offline"]); self.assertFalse(res["unchanged_declared_basis"])
    def test_removed_asset_marks_dependents(self):
        b=copy.deepcopy(CURRENT);del b["assets"]["data"]
        code,res=self.run_case("recheck",GRAPH,b)
        self.assertEqual(code,0);self.assertEqual(res["recheck"],["db","screen"])
    def test_declared_but_uncovered_changed_asset(self):
        a=copy.deepcopy(GRAPH);a["assets"]["help"]="k";b=copy.deepcopy(CURRENT);b["assets"]["help"]="k2"
        self.assertEqual(self.run_case("recheck",a,b)[0],1)
    def test_foreign_or_old_basis_never_produces_reuse(self):
        for change in ({"basis":"r6"},{"project":"other"}):
            b=copy.deepcopy(CURRENT);b.update(change)
            self.assertEqual(self.run_case("recheck",GRAPH,b)[0],2)
    def test_bad_graph_cycle_unknown_empty_duplicate_rejected(self):
        for mutate in (lambda a:a["derives"].update(schema=["ui"]),lambda a:a["checks"].update(x=["ghost"]),
                       lambda a:a["checks"].update(x=[]),lambda a:a["checks"].update(x=["ui","ui"])):
            a=copy.deepcopy(GRAPH);mutate(a);self.assertEqual(self.run_case("recheck",a,CURRENT)[0],2)
    def test_duplicate_json_key_is_not_last_one_wins(self):
        self.assertEqual(self.run_case("recheck",GRAPH,'{"project":"bad","project":"demo","basis":"r7","assets":{}}')[0],2)

if __name__=="__main__":
    unittest.main()
