"""Words that a message passes on from someone else are never offered as the user's own decision."""

import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import capture  # noqa: E402
import record  # noqa: E402

EMPTY = {"objective": {"text": "g", "quote": "g"}, "items": [], "checks": []}


def quotes(text):
    return [row["quote"] for row in capture.candidates(text, EMPTY, record)]


class WhoseWordsTests(unittest.TestCase):
    def test_the_labelled_messages(self):
        with open(os.path.join(HERE, "fixtures", "whose-words.json"), encoding="utf-8") as handle:
            sets = json.load(handle)
        for name in "AB":
            for row in sets[name]:
                with self.subTest(set=name, text=row["text"][:60]):
                    self.assertEqual(sorted(quotes(row["text"])), sorted(row["own"]))

    def test_the_user_speaks_again_only_in_a_new_paragraph(self):
        self.assertEqual(quotes("Dana wrote:\nPlease never use Redis.\nLet's keep Kafka."), [])
        self.assertEqual(quotes("Dana wrote:\n\nPlease never use Redis.\n\nLet's keep Kafka."), ["Let's keep Kafka."])

    def test_an_unclosed_quotation_runs_to_the_end(self):
        self.assertEqual(quotes('Never poll.\n"""\nNever use Redis.'), ["Never poll."])

    def test_a_long_message_does_not_stall_the_patterns(self):
        start = time.perf_counter()
        for text in ("a " * 8000 + ":\nx", ("from: a\n" * 1500) + "x", "comment " * 1900 + ":\nx", "a's " * 4000 + ":\n", "'''" * 5000):
            capture._without_others(text)
        self.assertLess(time.perf_counter() - start, 1)


if __name__ == "__main__":
    unittest.main()
