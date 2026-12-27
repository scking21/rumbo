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
import shutil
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


class PromptHookStartupTests(unittest.TestCase):
    """The prompt hook loads less on each prompt (0.3.85): capture.py's patterns compile when first used, the
    temp folder is found without tempfile, an empty keep runs no git, and the hooks keep compiled patterns."""

    def run_code(self, code, **env):
        out = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, timeout=60,
                             env=dict(os.environ, **env))
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout.strip().splitlines()[-1]

    def test_importing_capture_compiles_no_pattern(self):
        code = ("import re, sys; sys.path.insert(0, %r); calls = []; real = re.compile\n"
                "def counting(*a, **k):\n"
                "    if sys._getframe(1).f_code.co_filename.endswith('capture.py'): calls.append(a)\n"
                "    return real(*a, **k)\n"
                "re.compile = counting\n"
                "import capture; print(len(calls))") % SCRIPTS
        # 0.3.84 compiled 25 patterns here, CUES's included.
        self.assertEqual(self.run_code(code), "0")

    def test_capture_patterns_behave_as_compiled_ones(self):
        import capture
        for name in ("MONEY", "CLOCK", "DATE", "QUESTION", "CONTINUE", "WORK_MODE", "LIMIT_JOIN", "SCOPE"):
            lazy = getattr(capture, name)
            compiled = re.compile(lazy.pattern, lazy._flags)
            for text in ("Keep it under $400 by March 3 at 7pm.", "ok continue", "What time is it?",
                         "for this workshop only, and don't email anyone"):
                self.assertEqual([m.span() for m in lazy.finditer(text)], [m.span() for m in compiled.finditer(text)],
                                 (name, text))
            self.assertEqual(lazy.split("a and do not b"), compiled.split("a and do not b"))
        kinds = [kind for kind, _status, pattern in capture.CUES if pattern.search("From now on always ask me first.")]
        self.assertIn("rule", kinds)

    def test_the_temp_folder_is_the_one_tempfile_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            usable = os.path.join(tmp, "usable")
            os.makedirs(usable)
            code = ("import sys, tempfile; sys.path.insert(0, %r); import record; "
                    "print(record._temp_dir() == tempfile.gettempdir())") % SCRIPTS
            cases = [{}, {"TMPDIR": usable}, {"TMPDIR": usable + "/"}, {"TMPDIR": os.path.join(tmp, "missing")},
                     {"TMPDIR": "", "TEMP": usable}, {"TMPDIR": os.path.join(usable, "..", "usable")}]
            for case in cases:
                env = {key: value for key, value in os.environ.items() if key not in ("TMPDIR", "TEMP", "TMP")}
                env.update(case)
                out = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, timeout=30, env=env)
                self.assertEqual(out.stdout.strip(), "True", (case, out.stderr))

    def test_the_no_record_nudge_neither_imports_tempfile_nor_misplaces_its_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = os.path.join(tmp, "temp")
            os.makedirs(temp)
            record_path = os.path.join(tmp, "project", ".rumbo", "record.json")
            payload = json.dumps({"session_id": "nudge-start", "prompt": "Book the hall for March 3 at 7pm under $400."})
            code = ("import io, sys; sys.path.insert(0, %r); import record; sys.stdin = io.StringIO(%r); "
                    "record.main(['show', '--record', %r]); sys.stdout = sys.__stdout__; "
                    "print('TEMPFILE' if 'tempfile' in sys.modules else 'NONE')") % (SCRIPTS, payload, record_path)
            env = {key: value for key, value in os.environ.items()
                   if key not in ("RUMBO_STATE_DIR", "TEMP", "TMP", "CLAUDE_CODE_REMOTE", "RUMBO_KEEP_DIR")}
            env["TMPDIR"] = temp
            out = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, timeout=60, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(out.stdout.strip().splitlines()[-1], "NONE")
            self.assertTrue(any(name.endswith(".nudged") for name in os.listdir(os.path.join(temp, "rumbo"))))

    def test_cloud_loads_no_subprocess_or_tempfile_and_an_empty_keep_runs_no_git(self):
        code = ("import sys; sys.path.insert(0, %r); import cloud; "
                "print(' '.join(m for m in ('subprocess', 'tempfile') if m in sys.modules) or 'NONE')") % SCRIPTS
        self.assertEqual(self.run_code(code), "NONE")
        import cloud
        from unittest import mock
        with tempfile.TemporaryDirectory() as keep:
            with mock.patch.dict(os.environ, {"RUMBO_KEEP_DIR": keep}), \
                    mock.patch.object(cloud, "_project", side_effect=AssertionError("git ran")):
                self.assertIsNone(cloud.kept_note(os.path.join(keep, "p", ".rumbo", "record.json"), record))
            open(os.path.join(keep, "%s-%s.capsule" % ("a" * 12, "b" * 12)), "w").close()
            with mock.patch.dict(os.environ, {"RUMBO_KEEP_DIR": keep}), \
                    mock.patch.object(cloud, "_project", return_value=("c" * 12, False)) as project:
                self.assertIsNone(cloud.kept_note(os.path.join(keep, "p", ".rumbo", "record.json"), record))
                project.assert_called_once()


PATTERNS = [(r"(?P<a>\d+)-(?P<b>[a-z]+)", 0), (r"hello\s+WORLD", re.I), (rb"by\x00tes+", 0),
            (r"^x.*y$", re.M | re.S), ("[\u00e9\u2013]+", 0), (r"(a)(b)?(?:c) # note", re.X),
            (r"(?<![\d.])\$\s?(\d[\d,]*)(?:\.(\d{2}))?", 0), (r"\b(one|two|three)[^\S\n]+(past|to)\b", re.I)]


class PatternCacheTests(unittest.TestCase):
    """The hooks keep compiled patterns between runs (0.3.85); a kept pattern is the pattern Python builds."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        re.purge()
        self.addCleanup(re.purge)

    def cache(self):
        cache = record._PatternCache()
        cache.install(self.tmp.name)
        self.addCleanup(cache.uninstall)
        return cache

    def compile_all(self):
        """PATTERNS as the modules use them, through a lazy pattern; a bound method's __self__ is the pattern."""
        re.purge()
        return [record._LazyPattern(pattern, flags).search.__self__ for pattern, flags in PATTERNS]

    def test_a_kept_pattern_equals_the_one_python_compiles(self):
        plain = self.compile_all()
        first = self.cache()
        if first.path is None:
            self.skipTest("this Python has no re compiler to keep patterns for")
        self.compile_all()
        self.assertTrue(first.added)
        first.save()
        first.uninstall()
        second = self.cache()
        self.assertEqual(len(second.entries), len(PATTERNS))
        kept = self.compile_all()
        self.assertFalse(second.added)  # every pattern came from the file
        self.assertEqual(kept, plain)
        for pattern, fresh in zip(kept, plain):
            self.assertEqual((pattern.flags, pattern.groups, pattern.groupindex), (fresh.flags, fresh.groups, fresh.groupindex))
        texts = ["12-ab x", "HELLO   world", b"by\x00tesss", "x\nfoo\ny", "\u00e9\u2013", "abc ac", "a $1,200.50 fee",
                 "half past ONE  past"]
        for pattern, fresh, text in zip(kept, plain, texts):
            self.assertEqual([m.groups() for m in pattern.finditer(text)], [m.groups() for m in fresh.finditer(text)])

    def test_a_pattern_built_from_a_record_is_not_kept(self):
        cache = self.cache()
        if cache.path is None:
            self.skipTest("this Python has no re compiler to keep patterns for")
        quote = "Zanzibar Quuxworth pays $431"
        self.assertTrue(record._quote_pattern(quote).search("so " + quote + " today"))
        self.assertTrue(re.search(re.escape(quote), quote))
        self.assertFalse(cache.added)
        self.compile_all()
        cache.save()
        with open(cache.path, "rb") as handle:
            data = handle.read()
        self.assertNotIn(b"Quuxworth", data)
        self.assertIn(b"hello", data)

    def test_a_damaged_file_or_entry_falls_back_to_python(self):
        plain = self.compile_all()
        first = self.cache()
        if first.path is None:
            self.skipTest("this Python has no re compiler to keep patterns for")
        with open(first.path, "wb") as handle:
            handle.write(b"not a cache")
        first.uninstall()
        cache = self.cache()
        self.assertEqual(cache.entries, {})
        key = (PATTERNS[0][0], PATTERNS[0][1])
        cache.entries[key] = ("wrong", 0, b"\x00\x00", 0, {}, ())
        self.assertEqual(self.compile_all(), plain)
        self.assertNotEqual(cache.entries[key][0], "wrong")

    def test_an_unwritable_folder_only_skips_the_save(self):
        cache = record._PatternCache()
        cache.install(os.path.join(self.tmp.name, "missing"))
        self.addCleanup(cache.uninstall)
        self.compile_all()
        cache.save()
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "missing")))

    def test_past_the_limit_the_file_keeps_only_this_runs_patterns(self):
        cache = self.cache()
        if cache.path is None:
            self.skipTest("this Python has no re compiler to keep patterns for")
        cache.entries = {("old %d" % n, 0): ("x",) for n in range(cache.LIMIT + 1)}
        self.compile_all()
        cache.save()
        cache.uninstall()
        self.assertEqual(len(self.cache().entries), len(PATTERNS))

    def test_only_the_hooks_keep_patterns_and_their_answers_do_not_change(self):
        scripts = os.path.join(self.tmp.name, "scripts")
        shutil.copytree(SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
        project = os.path.join(self.tmp.name, "project")
        record_path = os.path.join(project, ".rumbo", "record.json")
        state = os.path.join(self.tmp.name, "state")
        transcript = os.path.join(ROOT, "tests", "fixtures", "transcript.jsonl")
        env = dict(os.environ, RUMBO_STATE_DIR=state, RUMBO_LOG="0")
        env.pop("CLAUDE_CODE_REMOTE", None)

        def fresh():
            """The project and hook state as they were before any hook ran: a hook's answer depends on them."""
            shutil.rmtree(project, ignore_errors=True)
            shutil.rmtree(state, ignore_errors=True)
            os.makedirs(os.path.dirname(record_path))
            shutil.copy(os.path.join(ROOT, "tests", "fixtures", "workshop.json"), record_path)

        def kept():
            folder = os.path.join(scripts, "__pycache__")
            return sorted(n for n in os.listdir(folder) if n.startswith("rumbo-patterns.")) if os.path.isdir(folder) else []

        def run(command, prompt):
            payload = json.dumps({"session_id": "cache", "prompt": prompt, "transcript_path": transcript,
                                  "last_assistant_message": "Done.", "stop_hook_active": False})
            out = subprocess.run([sys.executable, os.path.join(scripts, "hook.py"), command, "--record", record_path],
                                 input=payload, text=True, capture_output=True, env=env, timeout=60)
            self.assertIn(out.returncode, (0, 1) if command == "check" else (0,), out.stderr)  # check: 1 is FAIL
            return out.stdout

        fresh()
        run("check", "")
        self.assertEqual(kept(), [])  # not a hook: Python's own compiler only
        prompt = "Keep the budget under $600 and start at 9:00 on March 12."
        for command in ("show", "pre-write", "stop-gate"):
            fresh()
            first = run(command, prompt)
            self.assertEqual(len(kept()), 1, command)
            fresh()
            self.assertEqual(run(command, prompt), first, command)
        with open(os.path.join(scripts, "__pycache__", kept()[0]), "rb") as handle:
            data = handle.read()
        with open(record_path, encoding="utf-8") as handle:
            doc = json.load(handle)
        for row in doc["items"] + [doc["objective"]]:
            self.assertNotIn(row["quote"].encode("utf-8"), data)  # the user's words stay in the project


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
