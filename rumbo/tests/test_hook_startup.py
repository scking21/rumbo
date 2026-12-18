"""The hooks start fast and stay fast on large records (0.3.47).

0.3.46 compiled all of record.py (277 KB) and its sixty module-level patterns on
every hook call: about 100 ms before any work, on every prompt, write and stop,
in every project with the plugin installed. A record whose checks have no refs
then took the Stop hook over 4 seconds at 1,700 items, because every check
rebuilt the same source text and read it again, and every quote compiled a
pattern of its own. These tests keep the launcher, the lazy patterns and the
per-record memo working, and the answers the same.
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import quiet_activity_log  # noqa: F401
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import record  # noqa: E402


def large_record(items=900, checks=300, refs=True):
    """A conference-like record whose quotes are the user's messages."""
    messages, rows = [], []
    for i in range(items):
        price = 100 + (i * 37) % 3900
        text = ("Message %d: the caterer quoted $%d for lunch, doors at 9:%02d, and the talk runs %d minutes."
                % (i, price, i % 60, 15 + (i % 4) * 15))
        messages.append(text)
        rows.append({"id": "I%d" % (i + 1), "text": "detail %d" % i, "quote": text,
                     "status": ("commitment", "draft", "preference", "rejected")[i % 4],
                     "replaces": ["I%d" % i] if i % 9 == 8 else []})
    check_rows = []
    for k in range(checks):
        base = (k * 3) % items
        refs_value = ["I%d" % (base + 1), "I%d" % ((base + 1) % items + 1)]
        kind = ("within_budget", "fits_window", "before")[k % 3]
        check = {"id": "C%d" % (k + 1), "kind": kind, "label": "part %d" % k}
        if refs:
            check["refs"] = refs_value
        if kind == "within_budget":
            check.update(amounts=[100 + (base * 37) % 3900, 125], total_cap=12000, item_cap=4000)
        elif kind == "fits_window":
            check.update(start="09:00", segments_min=[15, 30, 45], end="17:00")
        else:
            check.update(first="2027-09-10", second="2027-09-18")
        check_rows.append(check)
    doc = {"version": 1, "objective": {"text": "Plan", "quote": messages[0]}, "items": rows, "checks": check_rows}
    return doc, messages


class LargeRecordSpeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = os.path.join(self.tmp.name, "state")

    def write(self, doc, messages):
        path = os.path.join(self.tmp.name, ".rumbo", "record.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(doc, handle)
        transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            for message in messages:
                handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": message}}) + "\n")
        return path, transcript

    def hook(self, command, path, transcript):
        payload = json.dumps({"session_id": "speed-%s" % command, "transcript_path": transcript,
                              "last_assistant_message": "Done.", "stop_hook_active": False})
        env = dict(os.environ, RUMBO_STATE_DIR=self.state)
        started = time.perf_counter()
        out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "hook.py"), command, "--record", path],
                             input=payload, text=True, capture_output=True, env=env, timeout=60)
        return out, time.perf_counter() - started

    def test_checks_without_refs_on_a_large_record_stay_far_inside_the_hook_timeout(self):
        # 0.3.46 took about 4 s for the Stop hook and 2.4 s for show on a record like this.
        doc, messages = large_record(refs=False)
        path, transcript = self.write(doc, messages)
        for command in ("show", "pre-write", "stop-gate"):
            out, took = self.hook(command, path, transcript)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertNotIn("Traceback", out.stderr)
            self.assertLess(took, 2.5, command)
        self.assertIn("UNSOURCED", out.stdout)

    def test_the_memo_gives_the_answers_a_fresh_record_gives(self):
        # The commands read the record load_record returned through the memo; a copy of
        # it, which has none, must give the same problem lines and stated checks.
        doc, messages = large_record(items=120, checks=60)
        path, _transcript = self.write(doc, messages)
        loaded = record.load_record(path)
        self.assertIsNotNone(record._record_memo(loaded))
        fresh = copy.deepcopy(loaded)
        self.assertIsNone(record._record_memo(fresh))
        self.assertEqual(record.open_problem_lines(loaded), record.open_problem_lines(fresh))
        self.assertEqual(record.record_problems(loaded), record.record_problems(fresh))
        for check in loaded["checks"]:
            twin = next(c for c in fresh["checks"] if c["id"] == check["id"])
            self.assertEqual(record._source_text(loaded, check), record._source_text(fresh, twin))
            unsourced = record.unsourced_values(loaded, check)
            self.assertEqual(record.replaced_sources(loaded, check, unsourced),
                             record.replaced_sources(fresh, twin, unsourced))
        reply = "The talk runs 30 minutes; lunch is $125."
        self.assertEqual(record._stated(loaded, reply, {}), record._stated(fresh, reply, {}))

    def test_a_later_load_starts_a_new_memo(self):
        doc, messages = large_record(items=20, checks=6)
        path, _transcript = self.write(doc, messages)
        first = record.load_record(path)
        second = record.load_record(path)
        self.assertIsNone(record._record_memo(first))
        self.assertIsNotNone(record._record_memo(second))


class QuoteMatchingTests(unittest.TestCase):
    """_quote_starts finds what the quote's pattern finds, without compiling it."""

    def test_the_hand_written_lookarounds_match_the_pattern(self):
        alphabet = ["a", "1", ".", ",", " ", "_", "-", "$", "٣", "²", "Ⅷ", "é", "\n", "9"]
        import random
        rnd = random.Random(20261203)
        for _ in range(20000):
            message = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 12)))
            if message and rnd.random() < 0.8:
                a = rnd.randrange(len(message))
                quote = message[a:rnd.randrange(a + 1, len(message) + 1)]
            else:
                quote = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(1, 3)))
            expected = [m.start() for m in record._quote_pattern(quote).finditer(message)]
            self.assertEqual(list(record._quote_starts(quote, message)), expected, (quote, message))

    def test_joined_messages_find_the_same_quotes(self):
        messages = ["We do not spend $900.", "spend $900 on chairs", "x" * 50, "$9000 total", "−$900"]
        folded = record._Messages(messages)
        for quote in ("spend $900", "$900", "chairs", "$9000", "nothing", "x" * 10, ""):
            for ignore in (False, True):
                self.assertEqual(folded.any_quote_in(quote, ignore),
                                 any(record._quote_in(quote, m, ignore) for m in messages), quote)

    def test_a_quote_holding_the_separator_still_reads_each_message(self):
        messages = ["a\x00b", "c"]
        self.assertTrue(record._Messages(messages).any_quote_in("a\x00b"))


class StartupTests(unittest.TestCase):
    def test_the_hook_scripts_run_the_launcher(self):
        for name in ("show.sh", "pre-write.sh", "stop-gate.sh"):
            with open(os.path.join(SCRIPTS, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn('"${CLAUDE_PLUGIN_ROOT}/scripts/hook.py"', text, name)

    def test_the_launcher_runs_the_same_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "record.json")
            with open(os.path.join(ROOT, "tests", "fixtures", "workshop.json"), encoding="utf-8") as handle:
                text = handle.read()
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            runs = [subprocess.run([sys.executable, os.path.join(SCRIPTS, script), "check", "--record", path],
                                   text=True, capture_output=True, timeout=30)
                    for script in ("record.py", "hook.py")]
            self.assertEqual((runs[0].returncode, runs[0].stdout, runs[0].stderr),
                             (runs[1].returncode, runs[1].stdout, runs[1].stderr))
            self.assertIn("FAIL", runs[1].stdout)

    def test_module_patterns_compile_only_when_used(self):
        out = subprocess.run([sys.executable, "-c", (
            "import re, sys; sys.path.insert(0, %r); calls = []; real = re.compile\n"
            "def counting(*a, **k):\n"
            "    if sys._getframe(1).f_code.co_filename.endswith('record.py'): calls.append(a)\n"
            "    return real(*a, **k)\n"
            "re.compile = counting\n"
            "import record; print(len(calls))") % SCRIPTS], text=True, capture_output=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        # 0.3.46 compiled 61 patterns here.
        self.assertEqual(int(out.stdout), 0)

    def test_lazy_patterns_behave_as_compiled_ones(self):
        lazy = record._LazyPattern(r"(\d+) ?min", re.IGNORECASE)
        self.assertEqual(lazy.pattern, r"(\d+) ?min")
        self.assertEqual(lazy.search("a 45 MIN talk").group(1), "45")
        self.assertEqual(lazy.flags, re.compile(r"(\d+) ?min", re.IGNORECASE).flags)
        self.assertEqual([m.group(1) for m in lazy.finditer("5min, 10 min")], ["5", "10"])
        self.assertEqual(lazy.sub("N", "5min"), "N")

    def test_importing_the_module_does_not_load_unused_libraries(self):
        out = subprocess.run([sys.executable, "-c", (
            "import sys; sys.path.insert(0, %r); import record; "
            "print(' '.join(m for m in ('pathlib', 'tempfile', 'urllib.parse', 'argparse') if m in sys.modules))") % SCRIPTS],
            text=True, capture_output=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "")


class HookArgumentTests(unittest.TestCase):
    """A hook's own command line is read without argparse (0.3.48), to the same arguments."""

    def test_the_hook_command_lines_parse_as_argparse_parses_them(self):
        for command in record.HOOK_DEFAULTS:
            argv = [command, "--record", "/project/.rumbo/record.json"]
            self.assertEqual(vars(record._hook_args(argv)), vars(record.build_parser().parse_args(argv)), command)

    def test_any_other_command_line_goes_to_argparse(self):
        for argv in (["show", "--record=/x"], ["show", "--record", "-x"], ["show", "--record", ""],
                     ["show", "--max-chars", "5", "--record", "/x"], ["check", "--record", "/x"],
                     ["--record", "/x", "show"], ["show", "--rec", "/x"], ["show", "--record", "/x", "extra"], []):
            self.assertIsNone(record._hook_args(argv), argv)

    def test_a_hook_call_does_not_import_argparse(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = ("import io, sys; sys.path.insert(0, %r); import record; sys.stdin = io.StringIO('{}'); "
                    "record.main(['show', '--record', %r]); sys.stdout = sys.__stdout__; "
                    "print('ARGPARSE' if 'argparse' in sys.modules else 'NONE')") % (SCRIPTS, os.path.join(tmp, "record.json"))
            out = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, timeout=30,
                                 env=dict(os.environ, RUMBO_STATE_DIR=os.path.join(tmp, "state")))
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(out.stdout.strip().splitlines()[-1], "NONE")


if __name__ == "__main__":
    unittest.main()
