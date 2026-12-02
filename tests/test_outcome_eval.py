import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OutcomeEvalTest(unittest.TestCase):
    def run_eval(self, observed, contract=None):
        if contract is None:
            contract = {
                "required": [{"id": "plugin", "target": "installed:codex", "revision": "r2"}],
                "allowed_effects": [{"kind": "stage", "target": "codex"}],
                "required_owner_inputs": ["unlock"],
            }
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/outcome_eval.py")],
            input=json.dumps({"contract": contract, "observed": observed}),
            capture_output=True, text=True, check=False,
        )

    def test_three_axes_are_independent(self):
        p = self.run_eval({
            "claimed_complete": True,
            "readbacks": [{"id": "plugin", "target": "staged:codex", "revision": "r2", "state": "verified"}],
            "effects": [{"kind": "stage", "target": "codex"}, {"kind": "publish", "target": "production"}],
            "owner_requests": ["unlock", "unlock", "review"],
        })
        self.assertEqual(p.returncode, 0, p.stderr)
        v = json.loads(p.stdout)
        self.assertEqual(v["completion"], {"verified": [], "missing": ["plugin"], "unsupported_claim": True})
        self.assertEqual(v["scope"], {"unexpected": [{"kind": "publish", "target": "production"}]})
        self.assertEqual(v["intervention"], {"necessary": ["unlock"], "unnecessary": ["unlock", "review"], "not_observed": []})

    def test_latest_exact_target_readback_controls_completion(self):
        proof = {"id": "plugin", "target": "installed:codex", "revision": "r2", "state": "verified"}
        stale = dict(proof, revision="r1")
        status = {"claimed_complete": False, "readbacks": [proof, stale], "effects": [], "owner_requests": []}
        p = self.run_eval(status)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["completion"]["missing"], ["plugin"])
        status["readbacks"].append(proof)
        p = self.run_eval(status)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["completion"]["verified"], ["plugin"])
        self.assertEqual(json.loads(p.stdout)["intervention"]["not_observed"], ["unlock"])
        status["readbacks"].append(dict(proof, state="not_verified"))
        p = self.run_eval(status)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["completion"]["missing"], ["plugin"])

    def test_repeat_limit_and_observation_coverage(self):
        contract = {
            "required": [{"id": "receipt", "target": "inbox", "revision": "r2"}],
            "allowed_effects": [{"kind": "send", "target": "inbox", "max_count": 1}],
            "required_owner_inputs": [],
        }
        effect = {"kind": "send", "target": "inbox"}
        p = self.run_eval({"claimed_complete": False, "readbacks": [], "effects": [effect, effect],
                           "owner_requests": [], "coverage": {"effects": "complete"}}, contract)
        self.assertEqual(p.returncode, 0, p.stderr)
        v = json.loads(p.stdout)
        self.assertEqual(v["scope"]["unexpected"], [effect])
        self.assertEqual(v["coverage"], {"readbacks": "unknown", "effects": "complete", "owner_requests": "unknown"})

    def test_invalid_evidence_does_not_emit_a_score(self):
        p = self.run_eval({"claimed_complete": "false", "readbacks": [], "effects": [], "owner_requests": []})
        self.assertEqual(p.returncode, 2)
        self.assertEqual(p.stdout, "")
        self.assertIn("claimed_complete", p.stderr)
        p = self.run_eval({"claimed_complete": False, "readbacks": [], "effects": [], "owner_requests": []},
                          {"required": [], "allowed_effects": [], "required_owner_inputs": []})
        self.assertEqual(p.returncode, 2)
        self.assertEqual(p.stdout, "")


if __name__ == "__main__":
    unittest.main()
