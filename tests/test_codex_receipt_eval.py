import copy
import subprocess
import sys
import unittest

from scripts.codex_receipt_eval import evaluate


def event(kind, request=1, generation=1, thread="test", connection="pipe"):
    return dict(kind=kind, request=request, generation=generation, thread=thread, connection=connection)


def score(*events, scope="isolated_both_directions"):
    return evaluate(dict(capture_scope=scope, observations=list(events)))["observed"]


class CodexReceiptTests(unittest.TestCase):
    def test_distinct_and_replay_invariant(self):
        rows = [event("request"), event("automated_response"), event("resolved"),
                event("request", 2, 2), event("resolved", 2, 2), event("aborted", 2, 2)]
        expected = dict(questions=2, resolutions=2, automated_responses=1, operator_responses=0,
                        aborted_without_observed_response=1, unresolved_provenance=0)
        self.assertEqual(score(*rows), expected)
        self.assertEqual(score(*[item for row in rows for item in (row, copy.copy(row))]), expected)

    def test_resolution_alone_does_not_prove_response_or_abort(self):
        self.assertEqual(score(event("request"), event("resolved"))["unresolved_provenance"], 1)
        self.assertEqual(score(event("resolved"))["operator_responses"], 0)

    def test_observed_operator_is_distinct_from_automation(self):
        rows = [event("request"), event("operator_response"), event("resolved")]
        self.assertEqual(score(*rows)["operator_responses"], 1)
        self.assertEqual(score(*rows)["automated_responses"], 0)
        self.assertEqual(score(*rows, event("automated_response"))["operator_responses"], 1)

    def test_conflict_only_within_open_window(self):
        request, automated, resolved, operator = map(event, (
            "request", "automated_response", "resolved", "operator_response"))
        self.assertEqual(score(request, automated, resolved, operator)["automated_responses"], 1)
        result = score(request, automated, operator, resolved)
        self.assertEqual((result["automated_responses"], result["operator_responses"],
                          result["unresolved_provenance"]), (0, 0, 1))

    def test_stale_occurrences_do_not_hide_valid_later_events(self):
        request, reply, resolved = map(event, ("request", "automated_response", "resolved"))
        result = score(reply, resolved, request, reply, resolved)
        self.assertEqual((result["automated_responses"], result["resolutions"]), (1, 1))

    def test_cli_rejects_duplicate_json_fields(self):
        result = subprocess.run([sys.executable, "scripts/codex_receipt_eval.py"],
                                input='{"capture_scope":"partial","capture_scope":"isolated_both_directions","observations":[]}',
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("duplicate JSON field", result.stderr)

    def test_old_late_and_unrelated_responses_never_count(self):
        response = event("operator_response")
        for change in (dict(generation=2), dict(thread="wrong"), dict(connection="other"),
                       dict(request="1"), dict(request=2)):
            with self.subTest(change=change):
                self.assertEqual(score(event("request"), dict(response, **change),
                                       event("resolved"))["operator_responses"], 0)
        self.assertEqual(score(response, event("request"))["operator_responses"], 0)
        self.assertEqual(score(event("request"), event("resolved"), response)["operator_responses"], 0)

    def test_scope_and_input_validation(self):
        self.assertEqual(evaluate(dict(capture_scope="partial", observations=[]))["capture_scope"], "partial")
        for invalid in (event("bogus"), event("request", True), event("request", ""),
                        event("request", -1), dict(event("request"), private_text="no")):
            with self.assertRaises(ValueError):
                score(invalid)
