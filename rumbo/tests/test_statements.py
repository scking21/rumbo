"""Decisions said as plain statements ("Mapbox is out.") or requirements ("Ask me before you publish.") are proposed."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import capture  # noqa: E402
import record  # noqa: E402

EMPTY = {"objective": {"text": "g", "quote": "g"}, "items": [], "checks": []}


def rows(name):
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as handle:
        return [line.rstrip("\n").split("\t") for line in handle if line.strip() and not line.startswith("#")]


class StatementTests(unittest.TestCase):
    def test_the_labelled_statements(self):
        # "m" and "f" name what is still wrong; a change that puts one right should relabel it.
        for name in ("statements.tsv", "requirements.tsv", "orders.tsv"):
            for label, sentence in rows(name):
                with self.subTest(sentence=sentence, label=label):
                    self.assertEqual(bool(capture.candidates(sentence, EMPTY, record)), label in "1f")

    def test_most_are_right(self):
        for name, share, others in (("statements.tsv", 0.9, 0.9), ("requirements.tsv", 0.8, 0.9), ("orders.tsv", 0.9, 0.85)):
            labels = [label for label, _sentence in rows(name)]
            self.assertGreaterEqual(labels.count("1") / (labels.count("1") + labels.count("m")), share)
            self.assertGreaterEqual(labels.count("0") / (labels.count("0") + labels.count("f")), others)

    def test_what_is_out_is_ruled_out(self):
        for sentence in ("Mapbox is out.", "A native app is off the table.", "The footer has to go."):
            with self.subTest(sentence=sentence):
                self.assertEqual(capture.classify(sentence), ("reject", "rejected"))
        self.assertEqual(capture.classify("Two decimals everywhere."), ("constraint", "commitment"))

    def test_do_the_audit_first_is_an_order_and_not_a_question(self):
        self.assertEqual(capture.classify("Do the audit first, then the write up."), ("rule", "commitment"))
        for sentence in ("Do the tests pass", "Do the tests run first?"):
            self.assertIsNone(capture.classify(sentence))

    def test_a_long_line_does_not_stall_the_patterns(self):
        import time
        start = time.perf_counter()
        for line in ("a-" * 190, "word " * 14, "the " + "a b " * 7, "same " + "x" * 390, "one " + "a-b " * 13, "a " * 199, "the a " * 60 + "should", "without " + "a " * 190,
                     "ask " + "before " * 55, "do " + "a first " * 45, "write " + "a before " * 40,
                     "go back to the " + "a and " * 60, "a-b " * 7 + "first, " + "a " * 40):
            capture.classify(line)
        self.assertLess(time.perf_counter() - start, 1)


if __name__ == "__main__":
    unittest.main()
