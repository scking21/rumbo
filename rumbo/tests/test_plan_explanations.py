"""Check the record as saved, including decimals outside binary float precision."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import quiet_activity_log  # noqa: F401
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record.py"
SPEC = importlib.util.spec_from_file_location("plan_record", SCRIPT)
record = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(record)


def budget(amounts, cap, **fields):
    return dict(kind="within_budget", id="event", amounts=amounts, total_cap=cap, **fields)


def document(quote, *checks, items=None):
    return dict(version=1, objective=dict(text="Plan", quote=quote), items=items or [], checks=list(checks))


def cli(raw, command="explain"):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "record.json"
        path.write_bytes(raw)
        result = subprocess.run([sys.executable, str(SCRIPT), command, "--record", str(path)],
                                capture_output=True, text=True, timeout=10)
        assert path.read_bytes() == raw
        return result


class PlanExplanationTests(unittest.TestCase):
    def test_float_rounding_cannot_hide_a_real_overrun(self):
        for value, cap, difference in [("1.00000000000000001", 1, "0.00000000000000001"),
                                       ("0.10000000000000000000000000001", 0.1, "0." + "0"*28 + "1"),
                                       ("1e-330", 0, "0." + "0"*329 + "1")]:
            with self.subTest(value=value):
                doc = document(f"Printing costs ${value}. Budget ${cap}.", budget(["raw"], cap))
                raw = json.dumps(doc).replace('"raw"', value).encode()
                result = cli(raw)
                self.assertEqual(result.returncode, 1, result.stderr)
                row = json.loads(result.stdout)["checks"][0]
                self.assertEqual(row["status"], "FAIL")
                self.assertEqual(row["total_margin"], "-" + difference)
                self.assertEqual(row["unsourced"], [])
                self.assertIn(" by " + difference, cli(raw, "check").stdout)

    def test_swapped_roles_contradict_a_passing_calculation(self):
        variants = ["The venue costs $900. Our total budget is $100.",
                    "Our $100 budget covers the venue fee of $900.",
                    "Budget USD 100. Fee USD 900.",
                    "Budget one hundred dollars. The venue costs nine hundred dollars.",
                    "Price £0.9k. Limit £100."]
        for quote in variants:
            with self.subTest(quote=quote):
                doc = document(quote, budget([100], 900, label="The cost is $100"))
                row = record.explain_checks(doc)[0]
                self.assertEqual(row["status"], "UNSOURCED")
                self.assertTrue(row["arithmetic_ok"])
                self.assertEqual(row["unsourced"], ["amounts 100", "total_cap 900"])
                self.assertEqual(row["quoted_limits_used_as_prices"], ["amounts[0]"])
                doc["checks"] = [budget([900], 100)]
                row = record.explain_checks(doc)[0]
                self.assertEqual((row["status"], row["unsourced"], row["total_margin"]), ("FAIL", [], "-800"))

    def test_a_line_allowance_and_an_unlabeled_total_do_not_prove_a_reversal(self):
        for ending in ("We have $600 total.", "We have $600 for the evening.",
                       "We can pay $600 in total.", "We have a $600 budget."):
            doc = document("They'll cover up to $200 for food. " + ending, budget([200], 600))
            row = record.explain_checks(doc)[0]
            self.assertEqual((row["status"], row["unsourced"]), ("PASS", []), ending)
        price = document("The booking price is up to $200 and we can spend $500.", budget([200], 500))
        self.assertEqual(record.explain_checks(price)[0]["status"], "PASS")
        self.assertEqual(record.explain_checks(price, review_roles=True)[0]["status"], "REVIEW")

    def test_alternate_money_labels_preserve_direction_and_arithmetic(self):
        for quote in ("They quoted us $480, but we can only spend $120.",
                      "The supplier bill comes to $480. Funding is $120.",
                      "We have a $120 spending cap. The quote is $480 before taxes.",
                      "With $120 available in total, the $480 service invoice is too high.",
                      "The bid is $480 against a $120 overall travel cap.",
                      "We are limited to $120. The shop asks $480.",
                      "Approved amount: USD 120. Expected spend: USD 480.",
                      "Our limit is just £120. The projected outlay totals £480.",
                      "The budget stops at $120. Claimed expenses are $480.",
                      "Our $120 allowance won't cover the $480 repair bill.",
                      "The rent is 480 dollars and we have 120 dollars available."):
            with self.subTest(quote=quote):
                swapped = record.explain_checks(document(quote, budget([120], 480)))[0]
                self.assertEqual(swapped["status"], "UNSOURCED")
                self.assertEqual(swapped["quoted_limits_used_as_prices"], ["amounts[0]"])
                correct = record.explain_checks(document(quote, budget([480], 120)))[0]
                self.assertEqual((correct["status"], correct["unsourced"]), ("FAIL", []))

    def test_cost_qualifiers_never_convert_a_price_into_a_limit(self):
        for cost in ("The repairs cost $480 altogether.",
                     "The supplier quoted $480 altogether.",
                     "The total cost is 480 dollars altogether.",
                     "The invoice is $480 available on request.",
                     "The fee is $480 for all services."):
            doc = document("Our $120 budget for repairs falls short. " + cost, budget([120], 480))
            for strict in (True, False):
                with self.subTest(cost=cost, strict=strict):
                    row = record.explain_checks(doc, review_roles=strict)[0]
                    self.assertEqual(row["status"], "UNSOURCED")
                    self.assertNotIn("basis", row["lines"][0])

    def test_equal_roles_can_straddle_the_amount_but_not_a_clause(self):
        for ending in ("Our total budget is the $480 bid.",
                       "The invoice of $480 sets our budget.",
                       "The $480 package price is also our budget.",
                       "Our total limit matches the 480 dollar quote.",
                       "Our budget equals the quoted price of $480."):
            doc = document("We allocated $120 to repairs. " + ending, budget([120], 480))
            row = record.explain_checks(doc, review_roles=True)[0]
            self.assertEqual((row["status"], row["lines"][0].get("basis")), ("PASS", "allocation"), ending)

        for ending in ("Our total budget is below the $480 bid.",
                       "Our budget is not the $480 bid.",
                       "The invoice of $480 is over our budget.",
                       "The invoice of $480. That sets our budget.",
                       "The invoice of $480 could set our budget.",
                       "The bid of $480 and the fee of $15 set our budget.",
                       "The $480 bid is also above our budget."):
            doc = document("We allocated $120 to repairs. " + ending, budget([120], 480))
            self.assertEqual(record.explain_checks(doc)[0]["status"], "UNSOURCED", ending)

    def test_fixed_allocation_is_distinct_from_a_unit_rate(self):
        for quote in ("Total budget $480. $120 is reserved for food.",
                      "We have $480 altogether. A separate $120 cap for food applies.",
                      "The $480 project budget includes a $120 travel allowance.",
                      "Our grant totals $480. We allocated $120 to supplies.",
                      "Of the $480 total grant, the sub-allowance is $120.",
                      "We have a $480 budget. Printing has its own $120 spending limit."):
            with self.subTest(quote=quote):
                doc = document(quote, budget([120], 480))
                row = record.explain_checks(doc, review_roles=True)[0]
                self.assertEqual((row["status"], row["role_sensitive_fields"]), ("PASS", []))
                self.assertEqual(row["lines"][0]["basis"], "allocation")
                self.assertNotIn("if_price_and_total_cap_swapped", row["lines"][0])
                rate = budget([dict(unit=120, quantity=2)], 480)
                two = document(quote + " Two people.", rate)
                row = record.explain_checks(two, review_roles=True)[0]
                self.assertEqual(row["status"], "REVIEW")
                self.assertNotIn("basis", row["lines"][0])

    def test_ambiguous_caps_do_not_silence_review(self):
        for quote in ("The limit is $120. Another limit is $480.",
                      "The $120 cap is our total budget. Food has a $480 allowance.",
                      "We set aside $120. The other number is $480.",
                      "The rate is $120. Another $120 allocation. The other figure is $480.",
                      "Price $120. The price changed to $480."):
            with self.subTest(quote=quote):
                row = record.explain_checks(document(quote, budget([120], 480)), review_roles=True)[0]
                self.assertEqual(row["status"], "REVIEW")
                self.assertNotIn("basis", row["lines"][0])

    def test_role_cues_stop_at_clause_boundaries(self):
        for quote in ("Budget $120. The repair, unlike the invoice, is $480.",
                      "Limit $120. The total project budget is $480.",
                      "Budget $120. The $480 monthly rental budget is provisional.",
                      "Budget $120. The $480 cap for an invoice is separate.",
                      "Budget $120. The invoice number is $480.",
                      "Food limit $120. Our total budget equals the invoice of $480.",
                      "Food limit $120. The $480 bid sets our total limit.",
                      "We requested a fee.\n$480. Budget $120."):
            with self.subTest(quote=quote):
                row = record.explain_checks(document(quote, budget([120], 480)))[0]
                self.assertEqual(row["status"], "PASS")

    def test_only_active_referenced_quotes_supply_roles(self):
        items = [dict(id="prior", text="price", quote="Cost $10", status="commitment"),
                 dict(id="now", text="price", quote="Cost $20", status="commitment", replaces=["prior"]),
                 dict(id="other", text="food", quote="Fee $10", status="commitment")]
        check = budget([dict(unit=10, quantity=2)], 20, refs=["prior", "now"])
        doc = document("Budget $10 for 2 seats.", check, items=items)
        row = record.explain_checks(doc)[0]
        self.assertEqual(row["quoted_limits_used_as_prices"], ["amounts[0].unit"])
        self.assertEqual(row["unsourced"], ["amounts unit 10", "total_cap 20"])
        # A separate active occurrence can give the same amount a second role.
        check["refs"].append("other")
        row = record.explain_checks(doc)[0]
        self.assertEqual(row["quoted_limits_used_as_prices"], [])
        self.assertIn("total_cap", row["price_or_total_roles_unconfirmed"])

    def test_adjacent_limit_and_price_mentions_do_not_imply_equality(self):
        for text in ("Our budget is one hundred and the price is $600.",
                     "Budget $100. The total budget is below the quoted price of $600.",
                     "Budget $100. The budget is not the package price $600."):
            row = record.explain_checks(document(text, budget([100], 600)))[0]
            self.assertEqual(row["status"], "UNSOURCED", text)

    def test_unlabeled_records_keep_value_only_behavior_and_name_missing_roles(self):
        row = record.explain_checks(document("$10 and $100", budget([10], 100)))[0]
        self.assertEqual(row["status"], "PASS")
        self.assertEqual(row["price_or_total_roles_unconfirmed"], ["amounts[0]", "total_cap"])

    def test_review_only_if_reassigning_an_uncertain_price_changes_the_result(self):
        doc = document("$10, $5, 2 tickets and $100", budget([dict(unit=10, quantity=2), 5], 100))
        row = record.explain_checks(doc, review_roles=True)[0]
        self.assertEqual(row["status"], "REVIEW")
        self.assertEqual(row["role_sensitive_fields"], ["amounts[0].unit", "amounts[1]"])
        self.assertEqual(row["lines"][0]["if_price_and_total_cap_swapped"],
                         {"total": "205", "total_cap": "10", "total_margin": "-195", "arithmetic_ok": False})
        # Two negative margins. The other line also exceeds the item limit.
        doc = document("$100, $9, $10 and $8", budget([100, 9], 10, item_cap=8))
        row = record.explain_checks(doc, review_roles=True)[0]
        self.assertEqual(row["role_sensitive_fields"], [])
        self.assertEqual(row["status"], "FAIL")
        doc = document("Fee $10. Total budget $100.", budget([10], 100))
        self.assertEqual(record.explain_checks(doc, review_roles=True)[0]["status"], "PASS")

    def test_capacity_uses_one_line_at_a_time_and_exact_floor(self):
        quote = "Tickets cost $0.10 each for 3. Fee $0.20. Budget $0.50."
        rate = dict(unit=0.1, quantity=3)
        check = budget([rate, 0.2], 0.5)
        row = record.explain_checks(document(quote, check))[0]
        self.assertEqual((row["status"], row["total"], row["total_margin"]), ("PASS", "0.5", "0"))
        self.assertEqual(row["lines"][0]["capacity"], dict(status="bounded", maximum_whole_quantity="3",
                                                          limited_by=["total_cap"]))
        check["item_cap"] = 0.29
        row = record.explain_checks(document(quote + " Per line $0.29.", check))[0]
        self.assertEqual((row["status"], row["lines"][0]["item_margin"]), ("FAIL", "-0.01"))
        self.assertEqual(row["lines"][0]["capacity"]["maximum_whole_quantity"], "2")
        self.assertEqual(row["lines"][0]["capacity"]["limited_by"], ["item_cap"])
        check["item_cap"] = 0.3
        row = record.explain_checks(document(quote + " Per line $0.30.", check))[0]
        self.assertEqual(row["lines"][0]["capacity"]["limited_by"], ["total_cap", "item_cap"])

    def test_capacity_never_promises_a_fix_when_other_lines_already_fail(self):
        for unit in (0, 5):
            check = budget([dict(unit=unit, quantity=2), 9], 8, item_cap=7)
            row = record.explain_checks(document("2 tickets", check))[0]
            self.assertEqual(row["lines"][0]["capacity"], dict(status="infeasible",
                                                               other_lines_exceed=["total_cap", "item_cap"]))
        check = budget([dict(unit=0, quantity=2), 5], 5)
        row = record.explain_checks(document("2 free seats, fee $5, budget $5.", check))[0]
        self.assertEqual(row["lines"][0]["capacity"], {"status": "no_price_limit"})

    def test_extreme_quotations_do_not_crash_or_round_in_the_ambient_context(self):
        quote = "A fee of $1e999999999999999999999 and 1e99999999 cents. Budget $25."
        self.assertEqual(record.unsourced_values(document(quote), budget([11], 25)), ["amounts 11"])
        self.assertFalse(record._is_money_sourced(1, "100.00000000000000000000000000001 cents"))
        self.assertFalse(record._is_money_sourced(1000, "$1.00000000000000000000000000001k"))

    def test_large_capacity_does_not_overflow_a_decimal_division_or_integer_string(self):
        check = budget([dict(unit=1e-300, quantity=1)], 10**4100)
        row = record.explain_checks(document("Estimate", check))[0]
        self.assertEqual(row["lines"][0]["capacity"]["maximum_whole_quantity"], "1" + "0"*4400)

    def test_window_and_day_margins_use_the_same_rules_as_check(self):
        window = dict(kind="fits_window", id="night", start="23:30", end="00:15",
                      end_next_day=True, segments_min=[55])
        deadline = dict(kind="before", id="date", first="2028-02-28", second="2028-03-01")
        old = dict(deadline, id="old", first="2028-04-01")
        deadline["replaces"] = ["old"]
        doc = document("Start 23:30, close 00:15. 55 minutes. 2028-02-28 and 2028-03-01.", old, window, deadline)
        result = cli(json.dumps(doc).encode())
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report["transcript_verified"])
        old, window, date = report["checks"]
        self.assertEqual(old, {"id": "old", "kind": "before", "status": "REPLACED"})
        self.assertEqual((window["finish"], window["margin_min"]), ("00:25 next day", -10))
        self.assertEqual((date["day_margin"], date["assumes_same_year"]), (2, False))

    def test_broken_input_is_distinct_from_content_problems(self):
        malformed = cli(b"{")
        self.assertEqual((malformed.returncode, malformed.stderr.strip()), (2, "RECORD_UNREADABLE"))
        invalid = cli(json.dumps(document("Estimate", budget([True], 1))).encode())
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("CHECK_BAD_VALUE", json.loads(invalid.stdout)["errors"][0])


if __name__ == "__main__":
    unittest.main()
