"""Decisions said as plain statements ("Mapbox is out.", "Two decimals everywhere.") are proposed."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import capture  # noqa: E402
import record  # noqa: E402

EMPTY = {"objective": {"text": "g", "quote": "g"}, "items": [], "checks": []}


def rows():
    with open(os.path.join(HERE, "fixtures", "statements.tsv"), encoding="utf-8") as handle:
        return [line.rstrip("\n").split("\t") for line in handle if line.strip() and not line.startswith("#")]


class StatementTests(unittest.TestCase):
    def test_the_labelled_statements(self):
        # "m" and "f" name what is still wrong; a change that puts one right should relabel it.
        for label, sentence in rows():
            with self.subTest(sentence=sentence, label=label):
                self.assertEqual(bool(capture.candidates(sentence, EMPTY, record)), label in "1f")

    def test_most_are_right(self):
        labels = [label for label, _sentence in rows()]
        self.assertGreaterEqual(labels.count("1") / (labels.count("1") + labels.count("m")), 0.9)
        self.assertGreaterEqual(labels.count("0") / (labels.count("0") + labels.count("f")), 0.9)

    def test_what_is_out_is_ruled_out(self):
        for sentence in ("Mapbox is out.", "A native app is off the table.", "The footer has to go."):
            with self.subTest(sentence=sentence):
                self.assertEqual(capture.classify(sentence), ("reject", "rejected"))
        self.assertEqual(capture.classify("Two decimals everywhere."), ("constraint", "commitment"))

    def test_a_long_line_does_not_stall_the_patterns(self):
        import time
        start = time.perf_counter()
        for line in ("a-" * 190, "word " * 14, "the " + "a b " * 7, "same " + "x" * 390, "one " + "a-b " * 13):
            capture.classify(line)
        self.assertLess(time.perf_counter() - start, 1)


if __name__ == "__main__":
    unittest.main()
