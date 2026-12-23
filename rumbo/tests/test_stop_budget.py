"""The Stop gate stays fast on large records and long sessions, and blocks when it runs out of time.

Claude Code cancels a hook at its timeout (10 s in hooks.json), and a cancelled Stop hook
renders no decision, so the turn ends unchecked. Quote lookups now use a word index once a
run's searches grow large, earlier decisions read each message once, and later corrections
read the session once; an alarm STOP_BUDGET seconds in turns whatever is still slow into a block.
"""
import contextlib
import io
import json
import os
import random
import signal
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402

QUOTE = "Yes, book the venue for the dinner"


class IndexTests(unittest.TestCase):
    def test_the_word_index_answers_as_every_message_would(self):
        rng = random.Random(7)
        words = ["venue", "caf\u00e9", "$900", "$9000", "not", "spend", "it's", "snake_case", "\u65e5\u672c", "2nd"]
        for _ in range(300):
            messages = [record._fold(" ".join(rng.choice(words) for _ in range(rng.randint(0, 12))))
                        for _ in range(rng.randint(0, 12))]
            indexed = record._Messages(messages)
            indexed.INDEX_WORK = 0
            for _ in range(5):
                source = rng.choice(messages) if messages else ""
                start = rng.randint(0, len(source))
                quote = source[start:start + rng.randint(0, 30)]
                for negation in (False, True):
                    self.assertEqual(indexed.any_quote_in(quote, negation),
                                     any(record._quote_in(quote, m, negation) for m in messages), (quote, messages))
                self.assertEqual(indexed.first_quote_in(quote),
                                 next((i for i, m in enumerate(messages) if record._quote_in(quote, m)), None))

    def test_retractions_and_corrections_read_once_answer_the_same(self):
        messages = ["Cancel the venue instead", "Use bullets instead of a table.", "Drop the venue", QUOTE]
        item = {"text": "venue", "quote": QUOTE, "status": "commitment"}
        rows = record._retracting(messages)
        self.assertEqual(record._retraction_for(item, messages, rows), record._retraction_for(item, messages))
        folded = [record._fold(m) for m in messages]
        named = record._named_corrections(messages)
        tables = record._CorrectionTables(folded)
        self.assertEqual(record._later_named_correction(item, QUOTE, folded, named, tables),
                         record._later_named_correction(item, QUOTE, folded, named))


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(os.path.join(project, ".rumbo"))
        self.record = os.path.join(project, ".rumbo", "record.json")
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump({"version": 1, "objective": {"text": "Dinner", "quote": QUOTE},
                       "items": [{"id": "I1", "text": "Venue", "quote": QUOTE, "status": "commitment"},
                                 {"id": "I2", "text": "Cake", "quote": "a cake nobody asked for", "status": "draft"}],
                       "checks": [{"id": "C1", "kind": "within_budget", "amounts": [900, 300], "total_cap": 1000}]},
                      handle)
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(self.transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                     "message": {"role": "user", "content": QUOTE}}) + "\n")
        self.env = mock.patch.dict(os.environ, {"RUMBO_STATE_DIR": os.path.join(self.tmp.name, "state"),
                                                "RUMBO_STOP_BUDGET": "0.3"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def stop(self):
        args = record.build_parser().parse_args(["stop-gate", "--record", self.record])
        out = io.StringIO()
        payload = json.dumps({"session_id": "s1", "transcript_path": self.transcript})
        started = time.monotonic()
        with mock.patch.object(sys, "stdin", io.StringIO(payload)), contextlib.redirect_stdout(out):
            code = record.cmd_stop_gate(args)
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())

    def test_slow_transcript_checks_block_with_what_was_found(self):
        with mock.patch.object(record, "record_behind_line", lambda record_, messages: time.sleep(5)):
            output = self.stop()
        self.assertEqual(output["decision"], "block")
        reason = output["reason"]
        self.assertIn("TRANSCRIPT_CHECK_UNFINISHED", reason)
        self.assertIn("C1", reason, "the record's own problems found before the alarm are kept")
        self.assertIn("items[1].quote: UNVERIFIED", reason, "so are the quotes checked before it")

    def test_slow_record_checks_block_too(self):
        with mock.patch.object(record, "record_problems", lambda record_: time.sleep(5)):
            output = self.stop()
        self.assertEqual(output["decision"], "block")
        self.assertIn("GATE_TIME_BUDGET", output["reason"])

    def test_no_alarm_is_left_behind(self):
        before = signal.getsignal(signal.SIGALRM)
        self.stop()
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0.0, 0.0))
        self.assertIs(signal.getsignal(signal.SIGALRM), before)

    def test_a_fast_gate_is_unchanged_by_the_budget(self):
        with mock.patch.dict(os.environ, {"RUMBO_STOP_BUDGET": "60"}):
            fast = self.stop()
        self.assertNotIn("UNFINISHED", fast["reason"])
        self.assertIn("items[1].quote: UNVERIFIED", fast["reason"])


if __name__ == "__main__":
    unittest.main()
