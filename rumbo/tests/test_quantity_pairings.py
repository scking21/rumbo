"""Cross-check unit/quantity assignment sensitivity against tiny exact permutations."""
from decimal import Decimal
from fractions import Fraction
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
SPEC = importlib.util.spec_from_file_location("pairing_reader", SCRIPT)
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)


def plan():
    return dict(version=1, objective=dict(text="Event", quote=(
        "Tickets cost $20 each for 2 people. Passes cost $90 each for 10 people. Total budget $500.")),
        items=[], checks=[dict(id="B", kind="within_budget",
                               amounts=[dict(unit=20, quantity=10), dict(unit=90, quantity=2)], total_cap=500)],
        target="Plan", outcomes=[dict(id="event", text="Event", owner="planner",
            acceptance="Fits budget", status="verified", evidence="Quote recorded", required_checks=["B"])])


class QuantityPairingsTests(unittest.TestCase):
    def test_supported_numbers_do_not_prove_their_pairing(self):
        doc = plan()
        ordinary, = reader.explain_checks(doc, review_roles=True)
        self.assertEqual(ordinary["status"], "PASS")
        self.assertNotIn("quantity_pairings", ordinary)
        row, = reader.explain_checks(doc, review_pairings=True)
        self.assertEqual((row["status"], row["arithmetic_ok"], row["total"]), ("REVIEW", True, "380"))
        self.assertEqual(row["quantity_pairings"], {
            "rate_lines": [0, 1], "sensitive": True,
            "minimum": {"total": "380", "largest_line": "200", "arithmetic_ok": True, "quantity_from": [0, 1]},
            "maximum": {"total": "940", "largest_line": "900", "arithmetic_ok": False, "quantity_from": [1, 0]},
        })
        self.assertEqual(doc, plan())

    def test_item_cap_alone_can_change_the_outcome(self):
        doc = plan()
        doc["checks"][0].update(total_cap=1000, item_cap=225)
        doc["objective"]["quote"] = doc["objective"]["quote"].replace("$500", "$1000. Item cap $225")
        row, = reader.explain_checks(doc, review_pairings=True)
        self.assertTrue(row["quantity_pairings"]["sensitive"])
        self.assertEqual(row["status"], "REVIEW")
        doc["checks"][0]["amounts"].append(230)
        doc["objective"]["quote"] += " Fixed $230."
        row, = reader.explain_checks(doc, review_pairings=True)
        self.assertFalse(row["quantity_pairings"]["sensitive"])
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(row["quantity_pairings"]["minimum"]["largest_line"], "230")

    def test_unrelated_lines_and_unknown_sources_do_not_create_review_decisions(self):
        doc = plan()
        doc["objective"]["quote"] = "No amounts confirmed."
        row, = reader.explain_checks(doc, review_pairings=True)
        self.assertEqual(row["status"], "UNSOURCED")
        self.assertTrue(row["quantity_pairings"]["sensitive"])
        for items in ([], [25], [dict(quantity=10, unit=20), 180]):
            check = dict(amounts=items, total_cap=500)
            self.assertIsNone(reader._quantity_pairings(check))
        doc["checks"][0]["amounts"][0]["quantity"] = 2
        doc["objective"]["quote"] = plan()["objective"]["quote"]
        row, = reader.explain_checks(doc, review_pairings=True)
        self.assertEqual(row["status"], "PASS")
        self.assertFalse(row["quantity_pairings"]["sensitive"])

    def test_extreme_precision_and_fixed_lines(self):
        tiny = Decimal("1e-350")
        huge = Decimal("99999999999999999999999999999.01")
        check = dict(total_cap=huge, amounts=[0, dict(unit=tiny, quantity=2), 0,
                                              dict(unit=huge, quantity=1)])
        bounds = reader._quantity_pairings(check)
        self.assertEqual(Fraction(bounds["minimum"]["total"]), Fraction(huge) + Fraction(tiny) * 2)
        self.assertEqual(Fraction(bounds["maximum"]["total"]), Fraction(huge) * 2 + Fraction(tiny))
        self.assertFalse(bounds["sensitive"])
        self.assertEqual(bounds["rate_lines"], [1, 3])
        self.assertEqual(bounds["maximum"]["quantity_from"], [3, 1])

    def test_extremes_are_attainable_and_match_enumeration(self):
        rnd = random.Random(381)
        for n in range(2, 6):
            for _ in range(20):
                units = [rnd.randrange(11) for i in range(n)]
                quantities = [rnd.randrange(8) for i in range(n)]
                cap, item, fix = rnd.randrange(120), rnd.choice([None, 20, 31]), rnd.randrange(32)
                check = dict(amounts=[fix] + [dict(unit=u, quantity=q) for u, q in zip(units, quantities)],
                             total_cap=cap, item_cap=item)
                pairs = reader._quantity_pairings(check)
                trials = []
                for permutation in itertools.permutations(quantities):
                    lines = [fix] + [u*q for u, q in zip(units, permutation)]
                    trials.append((sum(lines), max(lines), sum(lines) <= cap and (item is None or max(lines) <= item)))
                for key, fn in (("minimum", min), ("maximum", max)):
                    bound = pairs[key]
                    sources = bound["quantity_from"]
                    self.assertEqual(sorted(sources), list(range(1, n + 1)))
                    witness = [fix] + [u*quantities[j-1] for u, j in zip(units, sources)]
                    self.assertEqual((sum(witness), max(witness)), tuple(fn(t[i] for t in trials) for i in (0, 1)))
                    self.assertEqual((str(sum(witness)), str(max(witness))), (bound["total"], bound["largest_line"]))
                self.assertEqual(pairs["sensitive"], len({v[-1] for v in trials}) == 2)

    def test_handoff_cache_and_receipt_follow_the_selected_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "record.json"
            raw = json.dumps(plan()).encode()
            path.write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            cache = {}
            for roles, pairs in itertools.product((True, False), repeat=2):
                output = reader._handoff_result(path, root, digest, cache=cache, review_roles=roles,
                                                review_pairings=pairs, receipt_for="event")
                self.assertEqual(output["exit_code"], int(pairs))
                report = output["report"]
                self.assertEqual(report["status"], "CONTINUE" if pairs else "COMPLETE")
                if pairs:
                    self.assertIn("--review-pairings", report["outcome"]["next_action"])
                    self.assertNotIn("--review-roles", report["outcome"]["next_action"])
            cmd = [sys.executable, "-I", "-S", str(SCRIPT), "handoff", "--record", str(path), "--root", tmp,
                   "--review-pairings", "--stream"]
            result = subprocess.run(cmd, input=(digest+"\n")*2, text=True, capture_output=True, timeout=8)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual([json.loads(x)["report"]["status"] for x in result.stdout.splitlines()], ["CONTINUE"]*2)
            self.assertEqual(path.read_bytes(), raw)
