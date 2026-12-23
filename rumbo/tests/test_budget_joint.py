"""Quantities that fit together and the smallest whole line drops, in `explain`."""
from fractions import Fraction
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
SPEC = importlib.util.spec_from_file_location("plan_record_joint", SCRIPT)
record = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(record)


def explain(doc):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "record.json"
        path.write_text(json.dumps(doc))
        result = subprocess.run([sys.executable, str(SCRIPT), "explain", "--record", str(path)],
                                capture_output=True, text=True, timeout=10)
        return result.returncode, json.loads(result.stdout)["checks"]


def budget(amounts, cap, **extra):
    return dict(id="C1", kind="within_budget", amounts=amounts, total_cap=cap, **extra)


class JointQuantityTests(unittest.TestCase):
    def test_one_at_a_time_maxima_overspend_together(self):
        # Tickets 20 each for 10 and passes 90 each for 2 under 500 (PLANNING-MATH's pairing example).
        joint = record._joint_quantities(budget([{"unit": 20, "quantity": 10}, {"unit": 90, "quantity": 2}], 500))
        self.assertEqual(joint["fit_together"], [[25, 0], [20, 1], [16, 2], [11, 3], [7, 4], [2, 5]])
        self.assertFalse(joint["one_at_a_time_maxima_fit_together"])
        self.assertFalse(joint["truncated"])

    def test_item_cap_and_fixed_lines(self):
        joint = record._joint_quantities(budget(
            [40, {"unit": 12, "quantity": 4}, {"unit": 15, "quantity": 3}], 150, item_cap=60))
        self.assertEqual((joint["rate_lines"], joint["fit_together"]), ([1, 2], [[5, 3], [4, 4]]))

    def test_matches_brute_force(self):
        cases = [([7.5, {"unit": 3.25, "quantity": 2}, {"unit": 4, "quantity": 1}], 30, None),
                 ([{"unit": 2, "quantity": 1}, {"unit": 3, "quantity": 1}, {"unit": 5, "quantity": 1}], 17, 9),
                 ([10, {"unit": 0.75, "quantity": 3}, {"unit": 1.5, "quantity": 2}], 15.5, 12)]
        for amounts, cap, item_cap in cases:
            with self.subTest(amounts=amounts):
                check = budget(amounts, cap, **({} if item_cap is None else {"item_cap": item_cap}))
                rates = [Fraction(str(a["unit"])) for a in amounts if isinstance(a, dict)]
                left = Fraction(str(cap)) - sum((Fraction(str(a)) for a in amounts if not isinstance(a, dict)), Fraction(0))
                top = left if item_cap is None else min(left, Fraction(item_cap))
                fits = {c for c in itertools.product(*[range(int(top // r) + 1) for r in rates])
                        if sum(r * k for r, k in zip(rates, c)) <= left}
                frontier = sorted([list(c) for c in fits if all(
                    c[:j] + (c[j] + 1,) + c[j + 1:] not in fits for j in range(len(c)))], reverse=True)
                got = record._joint_quantities(check)
                self.assertEqual(got["fit_together"], frontier[:record.JOINT_QUANTITIES_MAX])
                self.assertEqual(got["truncated"], len(frontier) > record.JOINT_QUANTITIES_MAX)

    def test_not_reported_for_one_priced_line_a_free_line_or_an_overspent_fixed_part(self):
        self.assertIsNone(record._joint_quantities(budget([40, {"unit": 12, "quantity": 4}], 100)))
        self.assertIsNone(record._joint_quantities(budget([{"unit": 0, "quantity": 4}, {"unit": 3, "quantity": 1}], 100)))
        self.assertIsNone(record._joint_quantities(budget([200, {"unit": 2, "quantity": 4}, {"unit": 3, "quantity": 1}], 100)))

    def test_long_walks_stop_and_say_so(self):
        joint = record._joint_quantities(budget([{"unit": 0.01, "quantity": 1}] * 3, 1000))
        self.assertTrue(joint["truncated"])
        self.assertEqual(len(joint["fit_together"]), record.JOINT_QUANTITIES_MAX)


class TotalCapCutTests(unittest.TestCase):
    def test_offsite_example(self):
        cuts = record._total_cap_cuts([300, 270, 100], 600)
        self.assertEqual(cuts["over_by"], "70")
        self.assertEqual(cuts["fewest_lines"], {"count": 1, "example": [0]})
        self.assertEqual(cuts["keep_most"], {"drop": [2], "kept_total": "570", "dropped_total": "100"})

    def test_no_single_line_clears_it(self):
        cuts = record._total_cap_cuts(["120.50", "99.99", "80", "79.51"], "200")
        self.assertEqual(cuts["fewest_lines"]["count"], 2)
        # Keep the most, ties to fewer drops, checked over every subset.
        values = [Fraction(v) for v in ("120.50", "99.99", "80", "79.51")]
        best = max((sum(values[i] for i in keep), -(4 - len(keep)), keep)
                   for size in range(5) for keep in itertools.combinations(range(4), size)
                   if sum(values[i] for i in keep) <= 200)
        self.assertEqual(Fraction(cuts["keep_most"]["kept_total"]), best[0])
        self.assertEqual(len(cuts["keep_most"]["drop"]), -best[1])

    def test_within_budget_and_negative_lines(self):
        self.assertIsNone(record._total_cap_cuts([100, 50], 150))
        cuts = record._total_cap_cuts([100, -20, 90], 100)
        self.assertEqual(cuts["fewest_lines"]["count"], 1)
        self.assertNotIn(1, cuts["keep_most"]["drop"])
        self.assertIn("not_computed", record._total_cap_cuts([50, -10], -20))

    def test_explain_adds_both_fields(self):
        doc = dict(version=1, objective=dict(text="Offsite", quote="Venue $300, catering $45 per guest for 6 guests, AV $100, budget $600."),
                   items=[], checks=[budget([300, {"unit": 45, "quantity": 6}, 100], 600)])
        code, rows = explain(doc)
        self.assertEqual(code, 1)
        self.assertEqual(rows[0]["total_cap_cuts"]["keep_most"]["drop"], [2])
        self.assertNotIn("joint_quantities", rows[0])
        doc["objective"]["quote"] = "Tickets $20 each for 10, passes $90 each for 2, budget $500."
        doc["checks"] = [budget([{"unit": 20, "quantity": 10}, {"unit": 90, "quantity": 2}], 500)]
        _, rows = explain(doc)
        self.assertEqual(len(rows[0]["joint_quantities"]["fit_together"]), 6)
        self.assertNotIn("total_cap_cuts", rows[0])


if __name__ == "__main__":
    unittest.main()
