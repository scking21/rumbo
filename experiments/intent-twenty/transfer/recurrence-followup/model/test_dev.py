import unittest

from predictor import baseline, predict


def schedule(request, window=("2024-02-01", "2024-03-15"), history=()):
    return {"request": request, "window": list(window), "history": list(history)}


class RecurrenceTests(unittest.TestCase):
    start = "Repeat fortnightly starting on 2024-02-01. "
    move = "Move 2024-02-15 to 2024-02-20"
    regular = ["2024-02-01", "2024-02-20", "2024-02-29", "2024-03-14"]
    reset = ["2024-02-01", "2024-02-20", "2024-03-05"]

    def test_public_minimal_pair(self):
        for scope, days in [
            (" for that occurrence only.", self.regular),
            (" and restart the cycle there.", self.reset),
        ]:
            with self.subTest(scope=scope):
                case = schedule(self.start + self.move + scope)
                self.assertEqual(predict(case), {"action": "list", "dates": days})
                self.assertEqual(baseline(case)["dates"], self.reset)

    def test_due_history_with_move_before_anchor(self):
        case = schedule(
            "Reschedule the 2024-02-15 occurrence for 2024-02-20. "
            "Leave the rest on their original dates. Repeat every other Thursday.",
            history=[{"type": "completed", "date": "2024-02-03"},
                     {"type": "due", "date": "2024-01-18"}],
        )
        self.assertEqual(predict(case)["dates"], self.regular)

    def test_moved_in_from_outside_window(self):
        case = schedule(self.start + "One-off change: move 2024-02-01 to 2024-02-09.",
                        window=("2024-02-08", "2024-02-29"))
        self.assertEqual(predict(case)["dates"], ["2024-02-09", "2024-02-15", "2024-02-29"])

    def test_overlap_skips_and_count(self):
        case = schedule(self.start + "Move 2024-02-15 to 2024-02-29 just this once. "
                        "Skip 2024-02-01 and list only the first 2 remaining dates.")
        self.assertEqual(predict(case)["dates"], ["2024-02-29", "2024-03-14"])

    def test_move_beyond_cutoff(self):
        case = schedule(self.start + self.move + " for this one only. Stop before 2024-02-20.")
        self.assertEqual(predict(case)["dates"], ["2024-02-01"])

    def test_negated_and_contradictory_instructions(self):
        case = schedule(self.start + self.move + "; don't restart the cycle there.")
        self.assertEqual(predict(case)["dates"], self.regular)
        case = schedule(self.start + self.move + " as a one-off and restart the cycle there.")
        self.assertEqual(predict(case), {"action": "clarify"})

    def test_unscheduled_source_and_missing_history(self):
        case = schedule(self.start + "Move 2024-02-16 to 2024-02-20 for that occurrence only.")
        self.assertEqual(predict(case), {"action": "clarify"})
        case = schedule("Every other Thursday. " + self.move + " just this once.")
        self.assertEqual(predict(case), {"action": "clarify"})

    def test_bare_move_control(self):
        case = schedule(self.start + self.move + ".")
        self.assertEqual(predict(case), baseline(case))


if __name__ == "__main__":
    unittest.main()
