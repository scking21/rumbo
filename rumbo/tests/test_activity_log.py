"""The local activity log: what each hook did, what followed, and what the log never holds (0.3.72).

Rumbo's hooks run silent and the desktop app redacts their summaries, so a
hand scan of 358 transcripts was the only way to tell a useful hold from a
noisy one (2 useful, 13 noise). Each hook run now appends one metadata-only
line, the next run of the session says how an earlier hold or block turned
out, and `report` counts them.
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

try:
    import fcntl
except ImportError:
    fcntl = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "record.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import activity_log  # noqa: E402
import activity_stats  # noqa: E402

OBJECTIVE = "Please help me plan the conference on March 12."
PRINTER = "The printer needs the names by March 20."
CATERING = "The caterer quoted $650 and our budget is $600."
DEADLINE = {"id": "C1", "kind": "before", "label": "printer deadline", "first": "03-20", "second": "03-12",
            "refs": ["I1"]}
NAMES_IT = "The printer needs the names by March 20, but the conference is March 12."


def budget(amount):
    return {"id": "C2", "kind": "within_budget", "label": "catering", "amounts": [amount], "total_cap": 600,
            "refs": ["I2"]}


class LogCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.project = os.path.join(self.dir, "project")
        os.makedirs(os.path.join(self.project, ".rumbo"))
        self.record = os.path.join(self.project, ".rumbo", "record.json")
        self.log = os.path.join(self.dir, "log")
        self.env = dict(os.environ, RUMBO_STATE_DIR=os.path.join(self.dir, "state"), RUMBO_LOG_DIR=self.log)
        self.env.pop("RUMBO_LOG", None)
        self.transcript = os.path.join(self.dir, "t.jsonl")
        with open(self.transcript, "w", encoding="utf-8") as handle:
            for text in (OBJECTIVE, PRINTER, CATERING):
                handle.write(json.dumps({"type": "user", "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")
        self.checks([DEADLINE])

    def tearDown(self):
        self.tmp.cleanup()

    def checks(self, checks, item_text="Printer deadline"):
        document = {"version": 1, "objective": {"text": "Conference", "quote": OBJECTIVE},
                    "items": [{"id": "I1", "text": item_text, "quote": PRINTER, "status": "commitment"},
                              {"id": "I2", "text": "Catering", "quote": CATERING, "status": "commitment"}],
                    "checks": checks}
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(document, handle)

    def run_hook(self, command, payload, env=None, raw=None):
        proc = subprocess.run([sys.executable, SCRIPT, command, "--record", self.record],
                              input=raw if raw is not None else json.dumps(payload), text=True, capture_output=True,
                              env=env or self.env, timeout=20)
        return proc

    def stop(self, reply="Here is the plan.", chained=False, session="s1", env=None):
        payload = {"session_id": session, "transcript_path": self.transcript, "stop_hook_active": chained,
                   "last_assistant_message": reply}
        return self.run_hook("stop-gate", payload, env)

    def write(self, content="plan", target="plan.md", session="s1", env=None):
        payload = {"session_id": session, "cwd": self.project, "tool_name": "Write",
                   "tool_input": {"file_path": os.path.join(self.project, target), "content": content}}
        return self.run_hook("pre-write", payload, env)

    def show(self, prompt="hello", session="s1", env=None):
        return self.run_hook("show", {"session_id": session, "prompt": prompt}, env)

    def rows(self, directory=None):
        return activity_log.read_events(directory or self.log)

    def events(self, hook=None):
        return [row for row in self.rows() if row["hook"] not in ("outcome", "label") and hook in (None, row["hook"])]

    def outcome(self, event):
        found = [row["out"] for row in self.rows() if row["hook"] == "outcome" and row["of"] == event["id"]]
        self.assertLessEqual(len(found), 1)
        return found[0] if found else None


class HoldOutcomeTests(LogCase):
    def held(self):
        proc = self.write("first draft")
        self.assertIn('"deny"', proc.stdout)
        return self.events("pre_write")[-1]

    def test_a_hold_is_logged_and_the_same_write_again_is_a_pure_noise_signal(self):
        hold = self.held()
        self.assertEqual(hold["act"], "hold")
        self.assertEqual(self.write("first draft").stdout, "")
        self.assertEqual(self.outcome(hold), "rewrote_same")

    def test_a_changed_write_to_the_held_target_is_rewrote_changed(self):
        hold = self.held()
        self.write("second draft")
        self.assertEqual(self.outcome(hold), "rewrote_changed")

    def test_a_write_to_another_file_is_wrote_elsewhere(self):
        hold = self.held()
        self.write("first draft", target="other.md")
        self.assertEqual(self.outcome(hold), "wrote_elsewhere")

    def test_a_hold_with_no_later_write_stays_unresolved(self):
        hold = self.held()
        self.show()
        self.stop()
        self.assertIsNone(self.outcome(hold))

    def test_only_a_hold_gets_an_outcome(self):
        for _ in range(4):
            self.write("first draft", target="a.md", session="busy")
        acts = [row["act"] for row in self.events("pre_write")]
        self.assertEqual(acts, ["hold", "silent", "silent", "silent"])
        resolved = [row["of"] for row in self.rows() if row["hook"] == "outcome"]
        self.assertEqual(resolved, [self.events("pre_write")[0]["id"]], "only the hold has an outcome")

    @unittest.skipUnless(fcntl, "advisory locks need fcntl")
    def test_a_parallel_run_waits_for_the_pending_file_so_one_hold_gets_one_outcome(self):
        hold = self.held()
        state = os.path.join(self.dir, "state")
        pending = os.path.join(state, [name for name in os.listdir(state) if name.endswith(".pending")][0])
        payload = {"session_id": "s1", "cwd": self.project, "tool_name": "Write",
                   "tool_input": {"file_path": "plan.md", "content": "second draft"}}
        with open(pending, "r+") as locked:
            fcntl.flock(locked, fcntl.LOCK_EX)
            runner = subprocess.Popen([sys.executable, SCRIPT, "pre-write", "--record", self.record],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=self.env)
            runner.stdin.write(json.dumps(payload))
            runner.stdin.close()
            time.sleep(0.6)
            self.assertIsNone(runner.poll(), "the run must wait while another holds the pending file")
        self.assertEqual(runner.wait(timeout=20), 0)
        runner.stdout.close()
        self.write("third draft")
        outcomes = [row for row in self.rows() if row["hook"] == "outcome" and row["of"] == hold["id"]]
        self.assertEqual([row["out"] for row in outcomes], ["rewrote_changed"])

    def test_the_target_and_content_are_told_apart_by_hash_alone(self):
        self.held()
        self.write("first draft", target="other.md")
        first, second = self.events("pre_write")
        self.assertEqual(first["chash"], second["chash"])
        self.assertNotEqual(first["tgt"], second["tgt"])
        self.assertRegex(first["tgt"], r"^[0-9a-f]{8}$")


class BlockOutcomeTests(LogCase):
    def blocked(self):
        proc = self.stop()
        self.assertIn('"block"', proc.stdout)
        return self.events("stop")[-1]

    def test_a_block_followed_by_a_changed_record_is_record_changed(self):
        block = self.blocked()
        self.checks([DEADLINE, budget(650)])
        self.stop()
        self.assertEqual(self.outcome(block), "record_changed")

    def test_a_block_followed_by_a_reply_that_states_the_problem_is_reply_named(self):
        block = self.blocked()
        proc = self.stop(NAMES_IT)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(self.outcome(block), "reply_named")
        self.assertEqual(self.events("stop")[-1]["act"], "pass")

    def test_a_block_followed_by_nothing_new_is_no_change(self):
        block = self.blocked()
        self.stop("Still working on it.")
        self.assertEqual(self.outcome(block), "no_change")

    def test_a_repeat_and_a_late_block_are_told_apart_from_the_first(self):
        self.blocked()
        self.stop()
        self.stop()
        acts = [row["act"] for row in self.events("stop")]
        self.assertEqual(acts, ["block", "repeat", "repeat"])
        self.assertEqual(self.stop().stdout, "")
        self.assertEqual(self.events("stop")[-1]["act"], "pass")
        self.checks([DEADLINE, budget(650)])
        proc = self.stop()
        self.assertIn("C2: FAIL", proc.stdout)
        self.assertEqual(self.events("stop")[-1]["act"], "late")

    def test_each_open_block_is_resolved_once(self):
        first = self.blocked()
        self.stop(NAMES_IT)
        self.stop()
        self.assertEqual(self.outcome(first), "reply_named")
        resolved = [row["of"] for row in self.rows() if row["hook"] == "outcome"]
        self.assertEqual(len(resolved), len(set(resolved)))

    def test_sessions_do_not_resolve_each_other(self):
        block = self.blocked()
        self.stop(NAMES_IT, session="other")
        self.assertIsNone(self.outcome(block))

    def test_a_stop_that_passes_is_logged_as_a_pass(self):
        self.checks([])
        self.assertEqual(self.stop().stdout, "")
        self.assertEqual(self.events("stop")[0]["act"], "pass")


class RunRecordTests(LogCase):
    def test_every_hook_run_logs_its_act_its_time_and_the_bytes_it_printed(self):
        shown = self.show()
        held = self.write("draft")
        blocked = self.stop()
        by_hook = {row["hook"]: row for row in self.events()}
        self.assertEqual(by_hook["show"]["act"], "inject")
        self.assertEqual(by_hook["show"]["b"], len(shown.stdout.encode()))
        self.assertEqual(by_hook["pre_write"]["b"], len(held.stdout.encode()))
        self.assertEqual(by_hook["stop"]["b"], len(blocked.stdout.encode()))
        for row in by_hook.values():
            self.assertGreater(row["ms"], 0)
            self.assertEqual(row["v"], 1)

    def test_a_show_with_nothing_to_say_is_logged_as_silent(self):
        os.remove(self.record)
        self.assertEqual(self.show().stdout, "")
        row = self.events("show")[0]
        self.assertEqual((row["act"], row["b"], row["rec"]), ("silent", 0, None))

    def test_a_check_run_is_counted(self):
        proc = subprocess.run([sys.executable, SCRIPT, "check", "--record", self.record], capture_output=True,
                              text=True, env=self.env, timeout=20)
        self.assertEqual(proc.stderr, "")
        self.assertEqual([row["act"] for row in self.events("check")], ["run"])

    def test_the_record_hash_follows_the_record_bytes(self):
        self.show()
        self.checks([DEADLINE, budget(650)])
        self.show()
        first, second = self.events("show")
        self.assertNotEqual(first["rec"], second["rec"])


class PrivacyTests(LogCase):
    CANARIES = ("CANARYPROMPT", "CANARYREPLY", "CANARYCONTENT", "CANARYITEM", "canarydir", "CANARYSESSION")

    def test_no_canary_reaches_the_log_or_the_pending_file(self):
        self.checks([DEADLINE], item_text="CANARYITEM budget")
        session = "CANARYSESSION-1"
        self.show("CANARYPROMPT we decided on March 4", session=session)
        self.write("CANARYCONTENT", target="canarydir/CANARYCONTENT.md", session=session)
        self.write("CANARYCONTENT two", target="canarydir/CANARYCONTENT.md", session=session)
        self.stop("CANARYREPLY", session=session)
        self.stop("CANARYREPLY " + NAMES_IT, session=session)
        seen = 0
        for root in (self.log, os.path.join(self.dir, "state")):
            for name in os.listdir(root):
                path = os.path.join(root, name)
                with open(path, encoding="utf-8", errors="replace") as handle:
                    data = handle.read()
                seen += 1
                for canary in self.CANARIES:
                    self.assertNotIn(canary, data, "%s holds %s" % (name, canary))
                self.assertNotIn(self.dir, data)
        self.assertGreaterEqual(seen, 2)
        self.assertTrue(any(name.endswith(".pending") for name in os.listdir(os.path.join(self.dir, "state"))))

    def test_the_log_is_private_to_the_user(self):
        self.show()
        self.assertEqual(os.stat(self.log).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(self.log, activity_log.LOG_NAME)).st_mode & 0o777, 0o600)

    def default_env(self):
        """Hook env with neither RUMBO_LOG_DIR nor RUMBO_STATE_DIR set, as in a real install."""
        os.makedirs(os.path.join(self.dir, "tmp"), exist_ok=True)
        env = dict(self.env, HOME=os.path.join(self.dir, "home"), TMPDIR=os.path.join(self.dir, "tmp"))
        del env["RUMBO_LOG_DIR"]
        del env["RUMBO_STATE_DIR"]
        return env

    def test_the_default_location_is_under_home_and_never_the_project(self):
        self.show(env=self.default_env())
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "home", ".rumbo", "log", "events.jsonl")))
        self.assertEqual(os.listdir(os.path.join(self.project, ".rumbo")), ["record.json"])

    def test_report_reads_the_log_the_hooks_wrote_even_though_only_hooks_get_the_plugin_data_variable(self):
        hooks = dict(self.default_env(), CLAUDE_PLUGIN_DATA=os.path.join(self.dir, "data"))
        agent = {key: value for key, value in hooks.items() if key != "CLAUDE_PLUGIN_DATA"}
        self.show(env=hooks)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "data")))
        proc = subprocess.run([sys.executable, SCRIPT, "report", "--json"], capture_output=True, text=True, env=agent,
                              timeout=20)
        self.assertEqual(json.loads(proc.stdout)["hooks"]["show"]["runs"], 1)

    def test_a_run_with_its_own_state_directory_and_no_log_directory_stays_out_of_the_home_log(self):
        env = self.default_env()
        env["RUMBO_STATE_DIR"] = os.path.join(self.dir, "state")
        self.show(env=env)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "home", ".rumbo")))


class FailureTests(LogCase):
    SEQUENCE = (
        lambda self, env: self.show("We will meet on March 4", env=env),
        lambda self, env: self.write("draft", env=env),
        lambda self, env: self.write("draft again", env=env),
        lambda self, env: self.stop(env=env),
        lambda self, env: self.stop(NAMES_IT, env=env),
        lambda self, env: self.run_hook("show", None, env, raw="not json"),
        lambda self, env: self.run_hook("pre-write", None, env, raw=""),
        lambda self, env: self.run_hook("stop-gate", None, env, raw="[1, 2]"),
    )

    def results(self, env):
        state = tempfile.mkdtemp(dir=self.dir)
        env = dict(env, RUMBO_STATE_DIR=state)
        return [(proc.returncode, proc.stdout, proc.stderr) for proc in (call(self, env) for call in self.SEQUENCE)]

    def test_hook_output_is_byte_identical_with_the_log_on_and_off(self):
        off = self.results(dict(self.env, RUMBO_LOG="0"))
        self.assertFalse(os.path.exists(self.log))
        on = self.results(self.env)
        self.assertTrue(self.events())
        self.assertEqual(on, off)
        self.assertTrue(any(stdout for _, stdout, _ in off), "the sequence must print something")

    def test_the_off_switch_writes_nothing(self):
        self.results(dict(self.env, RUMBO_LOG="0"))
        self.assertFalse(os.path.exists(self.log))

    def test_a_log_directory_that_cannot_be_made_changes_nothing(self):
        blocker = os.path.join(self.dir, "file")
        open(blocker, "w").close()
        env = dict(self.env, RUMBO_LOG_DIR=os.path.join(blocker, "log"))
        self.assertEqual(self.results(env), self.results(dict(self.env, RUMBO_LOG="0")))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write anywhere")
    def test_a_log_directory_that_cannot_be_written_changes_nothing(self):
        os.makedirs(self.log, mode=0o500)
        env = dict(self.env)
        self.assertEqual(self.results(env), self.results(dict(self.env, RUMBO_LOG="0")))
        self.assertEqual(os.listdir(self.log), [])

    def test_a_symlinked_log_directory_is_never_followed(self):
        real = os.path.join(self.dir, "real")
        os.makedirs(real, mode=0o700)
        os.symlink(real, self.log)
        self.assertEqual(self.results(self.env), self.results(dict(self.env, RUMBO_LOG="0")))
        self.assertEqual(os.listdir(real), [])

    def test_a_symlinked_log_file_is_never_followed(self):
        os.makedirs(self.log, mode=0o700)
        target = os.path.join(self.dir, "elsewhere")
        open(target, "w").close()
        os.symlink(target, os.path.join(self.log, activity_log.LOG_NAME))
        self.assertEqual(self.results(self.env), self.results(dict(self.env, RUMBO_LOG="0")))
        self.assertEqual(os.path.getsize(target), 0)

    def test_a_record_py_without_activity_log_py_still_runs_hooks(self):
        alone = os.path.join(self.dir, "alone")
        os.makedirs(alone)
        shutil.copy(SCRIPT, alone)
        script = os.path.join(alone, "record.py")
        shown = subprocess.run([sys.executable, script, "show", "--record", self.record], input='{"session_id":"s"}',
                               capture_output=True, text=True, env=self.env, timeout=20)
        reference = self.show(session="s")
        self.assertEqual((shown.returncode, shown.stdout, shown.stderr), (0, reference.stdout, ""))
        report = subprocess.run([sys.executable, script, "report"], capture_output=True, text=True, env=self.env,
                                timeout=20)
        self.assertEqual(report.returncode, 2)
        self.assertIn("ACTIVITY_LOG_UNAVAILABLE", report.stderr)

    def test_hooks_never_load_the_report_statistics(self):
        alone = os.path.join(self.dir, "nostats")
        os.makedirs(alone)
        for name in ("record.py", "activity_log.py"):
            shutil.copy(os.path.join(os.path.dirname(SCRIPT), name), alone)
        script = os.path.join(alone, "record.py")
        shown = subprocess.run([sys.executable, script, "show", "--record", self.record], input='{"session_id":"s"}',
                               capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual((shown.returncode, shown.stdout, shown.stderr), (0, self.show(session="s").stdout, ""))
        self.assertEqual(len(self.events("show")), 2, "both hook runs were logged without activity_stats.py")
        report = subprocess.run([sys.executable, script, "report"], capture_output=True, text=True, env=self.env,
                                timeout=20)
        self.assertEqual(report.returncode, 2)
        self.assertIn("ACTIVITY_LOG_UNAVAILABLE: activity_stats.py", report.stderr)

    def test_a_relative_log_directory_is_refused(self):
        env = dict(self.env, RUMBO_LOG_DIR="relative-log")
        proc = self.show(env=env)
        self.assertEqual(proc.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(os.getcwd(), "relative-log")))

    def test_a_corrupt_pending_file_changes_nothing(self):
        self.write("draft")
        state = os.path.join(self.dir, "state")
        pending = [name for name in os.listdir(state) if name.endswith(".pending")]
        self.assertEqual(len(pending), 1)
        with open(os.path.join(state, pending[0]), "w") as handle:
            handle.write("{not json")
        proc = self.write("draft again")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertEqual(len(self.events("pre_write")), 2)


class RotationTests(LogCase):
    def test_a_full_log_is_rotated_and_old_rotations_are_dropped(self):
        os.makedirs(self.log, mode=0o700)
        path = os.path.join(self.log, activity_log.LOG_NAME)
        line = json_line({"v": 1, "id": "x", "t": time.time(), "sid": "A", "hook": "show", "act": "inject", "ms": 1, "b": 1})
        with open(path, "w") as handle:
            handle.write(line * (activity_log.MAX_BYTES // len(line) + 1))
        ancient = os.path.join(self.log, activity_log.LOG_NAME + ".1")
        recent = os.path.join(self.log, activity_log.LOG_NAME + ".2")
        for old, days in ((ancient, 100), (recent, 10)):
            open(old, "w").close()
            stamp = time.time() - days * 86400
            os.utime(old, (stamp, stamp))
        self.show()
        names = sorted(os.listdir(self.log))
        self.assertIn(activity_log.LOG_NAME, names)
        self.assertNotIn(activity_log.LOG_NAME + ".1", names)
        self.assertIn(activity_log.LOG_NAME + ".2", names)
        self.assertEqual(len(names), 3, names)
        self.assertLess(os.path.getsize(path), 1000)
        self.assertGreater(len(self.rows()), 1000, "the rotated file still counts in the report")

    def test_a_small_log_is_not_rotated(self):
        self.show()
        self.show()
        self.assertEqual(os.listdir(self.log), [activity_log.LOG_NAME])


def json_line(row):
    return json.dumps(row, separators=(",", ":")) + "\n"


NOW = 1800000000.0


def event(index, hook, act, seconds, sid="A", **fields):
    row = {"v": 1, "id": "e%d" % index, "t": NOW - 1000 + seconds, "sid": sid, "hook": hook, "act": act, "ms": 10,
           "b": 0, "rec": "r1"}
    row.update(fields)
    return row


def outcome(of, out):
    return {"v": 1, "hook": "outcome", "of": of, "out": out, "lag_s": 5, "t": NOW - 500}


def label(of, lab):
    return {"v": 1, "hook": "label", "of": of, "lab": lab, "t": NOW - 400}


class ReportTests(LogCase):
    def events_file(self, rows):
        os.makedirs(self.log, mode=0o700, exist_ok=True)
        with open(os.path.join(self.log, activity_log.LOG_NAME), "w") as handle:
            for row in rows:
                handle.write(json_line(row))

    def fixed(self):
        return [
            event(1, "show", "inject", 0, rec="r1", ms=10, b=400), event(2, "show", "inject", 10, rec="r1", ms=20, b=400),
            event(3, "show", "inject", 20, rec="r2", ms=30, b=400), event(4, "show", "inject", 30, rec="r2", ms=40, b=400),
            event(5, "show", "inject", 40, sid="B", rec="r9", ms=10, b=400),
            event(6, "pre_write", "hold", 100), event(7, "pre_write", "hold", 110), event(8, "pre_write", "hold", 120),
            event(9, "pre_write", "hold", 130), event(10, "pre_write", "context", 140),
            event(11, "pre_write", "silent", 150), event(12, "pre_write", "silent", 160),
            event(13, "stop", "block", 200, b=700), event(14, "stop", "repeat", 230, b=200),
            event(15, "stop", "block", 400, b=700), event(16, "stop", "block", 410, sid="B", b=700),
            event(17, "stop", "pass", 420),
            event(18, "check", "run", 430), event(19, "check", "run", 440),
            event(20, "show", "inject", -40 * 86400, rec="r1"),
            outcome("e6", "rewrote_changed"), outcome("e7", "rewrote_same"), outcome("e8", "wrote_elsewhere"),
            outcome("e13", "record_changed"), outcome("e14", "no_change"),
            label("e7", "noise"), label("e13", "noise"), label("e8", "useful"),
        ]

    def report(self, days=30):
        return activity_log.build_report(self.fixed(), days, NOW)

    def test_hook_runs_timing_and_bytes(self):
        hooks = self.report()["hooks"]
        # Five runs bound neither side of the median and only the lower side of p95.
        self.assertEqual(hooks["show"], {"runs": 5, "median_ms": 20, "p95_ms": 40, "bytes": 2000, "tokens_inferred": 500,
                                         "median_ci_ms": [None, None], "p95_ci_ms": [30, None]})
        self.assertEqual(hooks["stop"]["runs"], 5)
        self.assertEqual(hooks["stop"]["bytes"], 700 * 3 + 200)
        self.assertEqual(hooks["check"]["runs"], 2)
        self.assertEqual(hooks["pre_write"]["median_ms"], 10)

    def test_holds_count_only_resolved_ones_in_the_shares(self):
        pre = self.report()["sections"]["pre_write"]
        self.assertEqual((pre["holds"], pre["holds_resolved"], pre["context"], pre["silent"]), (4, 3, 1, 2))
        self.assertEqual(pre["outcome_shares"], {"rewrote_changed": 1 / 3, "rewrote_same": 1 / 3, "wrote_elsewhere": 1 / 3})

    def test_blocks_and_repeats_inside_sixty_seconds(self):
        stop = self.report()["sections"]["stop"]
        self.assertEqual((stop["blocks"], stop["blocks_resolved"], stop["passes"]), (4, 2, 1))
        self.assertEqual(stop["by_act"], {"block": 3, "repeat": 1, "late": 0})
        self.assertEqual(stop["outcome_shares"], {"record_changed": 0.5, "reply_named": 0.0, "no_change": 0.5})
        self.assertEqual(stop["repeats_within_60s"], 1, "only e14 follows a block of its session within 60 s")

    def test_show_counts_injections_per_session_and_the_unchanged_share(self):
        show = self.report()["sections"]["show"]
        self.assertEqual((show["injections"], show["sessions"], show["per_session"]), (5, 2, 2.5))
        self.assertEqual((show["compared_with_previous"], show["record_unchanged"]), (3, 2))
        self.assertAlmostEqual(show["unchanged_share"], 2 / 3)

    def test_the_window_leaves_out_older_events(self):
        self.assertEqual(self.report(days=30)["hooks"]["show"]["runs"], 5)
        self.assertEqual(self.report(days=60)["hooks"]["show"]["runs"], 6)

    def test_noise_signals_name_events_to_label_and_skip_the_labelled(self):
        signals = {item["signal"].split(",")[0]: item for item in self.report()["noise_signals"]}
        again = signals["a write was held"]
        self.assertEqual((again["events"], again["label"]), (1, []), "e7 is already labelled")
        nothing = signals["a stop was blocked and nothing changed or was named afterwards"]
        self.assertEqual((nothing["events"], nothing["label"]), (1, ["e14"]))
        repeated = [item for item in self.report()["noise_signals"] if "again within 60 s" in item["signal"]][0]
        self.assertEqual(repeated["label"], ["e14"])
        unchanged = [item for item in self.report()["noise_signals"] if "injected again" in item["signal"]][0]
        self.assertEqual((unchanged["events"], unchanged["label"]), (2, ["e4", "e2"]))

    def test_a_signal_samples_at_most_five_events_and_the_report_at_most_five_signals(self):
        rows = [event(n, "show", "inject", n, rec="same") for n in range(1, 10)]
        report = activity_log.build_report(rows, 30, NOW)
        self.assertEqual(len(report["noise_signals"]), 1)
        self.assertEqual(report["noise_signals"][0]["events"], 8)
        self.assertEqual(report["noise_signals"][0]["label"], ["e9", "e8", "e7", "e6", "e5"])
        self.assertLessEqual(len(self.report()["noise_signals"]), 5)

    def test_labels_show_how_often_the_proxy_agrees(self):
        # e7 rewrote_same vs noise: agree. e13 record_changed vs noise: disagree. e8 wrote_elsewhere: no proxy.
        self.assertEqual(self.report()["label_agreement"], {"labels": 3, "with_proxy": 2, "agree": 1})

    def test_there_is_no_composite_score(self):
        self.assertEqual(sorted(self.report()),
                         ["days", "hooks", "label_agreement", "labelling", "noise_signals", "sections"])
        self.assertNotIn("score", json.dumps(self.report()))

    def test_an_empty_log_reports_zeros(self):
        report = activity_log.build_report([], 30, NOW)
        self.assertEqual(report["hooks"]["show"]["runs"], 0)
        self.assertIsNone(report["sections"]["pre_write"]["outcome_shares"]["rewrote_same"])
        self.assertEqual(report["noise_signals"], [])

    def test_report_prints_text_and_json_from_the_file(self):
        self.events_file(self.fixed())
        env = dict(self.env)
        text = subprocess.run([sys.executable, SCRIPT, "report", "--days", "36500"], capture_output=True, text=True,
                              env=env, timeout=20)
        self.assertEqual((text.returncode, text.stderr), (0, ""))
        self.assertIn("pre_write holds: 4, resolved 3 in 1 session (rewrote_changed 33% [3 to 91%], rewrote_same 33% "
                      "[3 to 91%], wrote_elsewhere 33% [3 to 91%])", text.stdout)
        self.assertIn("p95 40 ms (at least 20 ms; bounding p95 from above needs 72 runs)", text.stdout)
        self.assertIn("about 500 tokens, inferred", text.stdout)
        self.assertIn("Labels: 3, of which 2 have a proxy verdict and the proxy agrees with 1.", text.stdout)
        data = subprocess.run([sys.executable, SCRIPT, "report", "--json", "--days", "36500"], capture_output=True,
                              text=True, env=env, timeout=20)
        self.assertEqual(json.loads(data.stdout)["sections"]["stop"]["blocks"], 4)

    def test_a_well_formed_line_of_another_shape_is_skipped_and_report_still_succeeds(self):
        odd = [{"t": NOW, "hook": "pre_write", "act": "hold"}, {"v": 1, "t": NOW, "hook": "outcome"},
               {"v": 1, "t": NOW, "hook": "label", "of": ["x"], "lab": "noise"},
               {"v": 1, "t": NOW, "hook": "stop", "act": "block", "id": "a", "sid": "A", "b": "12"},
               {"v": 2, "t": NOW, "hook": "show", "act": "inject", "id": "f", "sid": "A"},
               {"v": 1, "t": NOW, "hook": "future", "act": "x", "id": "g", "sid": "A"},
               {"v": 1, "t": True, "hook": "check", "act": "run", "id": "h", "sid": "A"}, [1], 3, None]
        self.events_file(odd + [event(1, "show", "inject", 0)])
        proc = subprocess.run([sys.executable, SCRIPT, "report", "--days", "36500", "--json"], capture_output=True,
                              text=True, env=self.env, timeout=20)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        data = json.loads(proc.stdout)
        self.assertEqual((data["hooks"]["show"]["runs"], data["hooks"]["stop"]["runs"]), (1, 0))
        self.assertEqual(data["hooks"]["pre_write"]["runs"], 0)

    def test_runs_without_a_session_id_are_left_out_of_the_per_session_numbers(self):
        rows = [event(1, "stop", "block", 0, sid="-"), event(2, "stop", "block", 10, sid="-"),
                event(3, "show", "inject", 20, sid="-", rec="r1"), event(4, "show", "inject", 30, sid="-", rec="r1"),
                event(5, "show", "inject", 40, sid="A", rec="r1")]
        report = activity_log.build_report(rows, 30, NOW)
        self.assertEqual(report["sections"]["stop"]["repeats_within_60s"], 0)
        show = report["sections"]["show"]
        self.assertEqual((show["injections"], show["in_sessions"], show["sessions"], show["per_session"]), (3, 1, 1, 1.0))
        self.assertEqual((show["compared_with_previous"], show["record_unchanged"]), (0, 0))

    def test_days_is_a_sane_whole_number_of_days(self):
        for days in ("0", "-5", "1" + "0" * 300, "x"):
            proc = subprocess.run([sys.executable, SCRIPT, "report", "--days", days], capture_output=True, text=True,
                                  env=self.env, timeout=20)
            self.assertEqual(proc.returncode, 2, days)
            self.assertNotIn("Traceback", proc.stderr)

    def test_the_text_report_has_no_python_none_and_counts_one_run_in_the_singular(self):
        self.events_file([event(1, "check", "run", 0)])
        proc = subprocess.run([sys.executable, SCRIPT, "report", "--days", "36500"], capture_output=True, text=True,
                              env=self.env, timeout=20)
        self.assertNotIn("None", proc.stdout)
        self.assertIn("check: 1 run,", proc.stdout)
        relative = subprocess.run([sys.executable, SCRIPT, "report"], capture_output=True, text=True,
                                  env=dict(self.env, RUMBO_LOG_DIR="rel"), timeout=20)
        self.assertEqual(relative.returncode, 0)
        self.assertNotIn("None", relative.stdout)

    def test_report_with_no_log_says_so_in_numbers(self):
        proc = subprocess.run([sys.executable, SCRIPT, "report"], capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("show: 0 runs, no timing", proc.stdout)
        self.assertIn("Labels: none yet", proc.stdout)

    def test_report_works_while_logging_is_off(self):
        self.events_file(self.fixed())
        proc = subprocess.run([sys.executable, SCRIPT, "report", "--days", "36500", "--json"], capture_output=True,
                              text=True, env=dict(self.env, RUMBO_LOG="0"), timeout=20)
        self.assertEqual(json.loads(proc.stdout)["sections"]["show"]["injections"], 6)


class IntervalTests(unittest.TestCase):
    def test_wilson_matches_newcombe_1998_table(self):
        # Newcombe, Statistics in Medicine 17 (1998), method 3 (score interval without continuity correction).
        for (k, n), (low, high) in {(81, 263): (0.2553, 0.3662), (15, 148): (0.0624, 0.1605),
                                    (0, 20): (0.0, 0.1611), (1, 29): (0.0061, 0.1718)}.items():
            got = activity_stats.wilson(k, n)
            self.assertAlmostEqual(got[0], low, places=4)
            self.assertAlmostEqual(got[1], high, places=4)
        self.assertIsNone(activity_stats.wilson(0, 0))

    def test_wilson_inverts_the_score_test(self):
        # Each bound p satisfies |k/n - p| = z * sqrt(p (1 - p) / n), solved here by bisection, independently.
        for k, n in ((2, 15), (7, 9), (40, 41)):
            for bound, side in zip(activity_stats.wilson(k, n), (-1, 1)):
                lo, hi = (0.0, k / n) if side < 0 else (k / n, 1.0)
                for _ in range(200):
                    mid = (lo + hi) / 2
                    inside = abs(k / n - mid) < activity_stats.Z95 * math.sqrt(mid * (1 - mid) / n)
                    if (side < 0) == inside:
                        hi = mid
                    else:
                        lo = mid
                self.assertAlmostEqual(bound, (lo + hi) / 2, places=9)

    def test_session_interval_counts_sessions_not_events(self):
        independent = activity_stats.session_interval([(1, 1)] * 6 + [(0, 1)] * 14)
        clustered = activity_stats.session_interval([(3, 3)] * 2 + [(0, 3)] * 4 + [(0, 1)] * 2)
        self.assertGreater(independent[2], 18)
        self.assertLess(clustered[2], 9, "twenty events in eight sessions that move together are worth few draws")
        self.assertGreater(clustered[1] - clustered[0], independent[1] - independent[0])
        self.assertEqual(activity_stats.session_interval([(2, 4)])[2], 1.0)
        self.assertIsNone(activity_stats.session_interval([]))

    def test_t_quantiles(self):
        self.assertEqual(activity_stats.t975(1), 12.706)
        self.assertEqual(activity_stats.t975(30), 2.042)
        self.assertAlmostEqual(activity_stats.t975(60), 2.0003, places=3)
        self.assertAlmostEqual(activity_stats.t975(120), 1.9799, places=3)

    def test_order_statistic_ranks_match_binomial_tables(self):
        self.assertEqual(activity_stats.order_ranks(10, 0.5), (2, 9))  # the classic median interval for n = 10
        self.assertEqual(activity_stats.order_ranks(5, 0.5), (None, None))
        self.assertEqual(activity_stats.runs_to_bound(0.95), 72)
        self.assertIsNone(activity_stats.order_ranks(71, 0.95)[1])
        self.assertIsNotNone(activity_stats.order_ranks(72, 0.95)[1])
        exact, approx = activity_stats.order_ranks(2000, 0.95), activity_stats.order_ranks(2001, 0.95)
        self.assertLessEqual(abs(exact[0] - approx[0]), 2)
        self.assertLessEqual(abs(exact[1] - approx[1]), 3)


class StratifiedLabelTests(unittest.TestCase):
    def rows(self):
        rows, outs = [], []
        for n in range(1, 21):
            rows.append(event(n, "pre_write", "hold", n * 100, sid="S%d" % (n % 7)))
            outs.append(outcome("e%d" % n, "rewrote_changed" if n <= 8 else "rewrote_same" if n <= 18 else "wrote_elsewhere"))
        return rows + outs

    def test_suggestions_come_from_every_proxy_group(self):
        report = activity_log.build_report(self.rows(), 30, NOW)
        nxt = report["labelling"]["pre_write"]["label_next"]
        self.assertEqual({name: len(ids) for name, ids in nxt.items()}, {"useful": 2, "noise": 2, "none": 2})
        self.assertTrue(set(nxt["useful"]) <= {"e%d" % n for n in range(1, 9)})
        self.assertTrue(set(nxt["noise"]) <= {"e%d" % n for n in range(9, 19)})
        self.assertEqual(report, activity_log.build_report(self.rows(), 30, NOW), "the same log suggests the same events")

    def test_agreement_table_per_proxy_and_corrected_share(self):
        rows = self.rows() + [label("e1", "useful"), label("e2", "noise"), label("e9", "noise"), label("e10", "noise"),
                              label("e11", "useful"), label("e19", "noise")]
        gate = activity_log.build_report(rows, 30, NOW)["labelling"]["pre_write"]
        self.assertEqual(gate["table"], {"useful": {"useful": 1, "noise": 1}, "noise": {"useful": 1, "noise": 2}})
        self.assertEqual((gate["by_proxy"]["rewrote_changed"]["agree"], gate["by_proxy"]["rewrote_changed"]["labelled"]), (1, 2))
        self.assertEqual((gate["by_proxy"]["rewrote_same"]["agree"], gate["by_proxy"]["rewrote_same"]["labelled"]), (2, 3))
        estimate, low, high = gate["corrected_useful_share"]
        self.assertAlmostEqual(estimate, 8 / 20 * 1 / 2 + 10 / 20 * 1 / 3 + 2 / 20 * 0, places=4)
        self.assertLess(low, estimate)
        self.assertGreater(high, estimate)

    def test_no_corrected_share_until_every_group_has_a_label(self):
        rows = self.rows() + [label("e1", "useful"), label("e9", "noise")]
        gate = activity_log.build_report(rows, 30, NOW)["labelling"]["pre_write"]
        self.assertIsNone(gate["corrected_useful_share"])
        text = activity_log.render(activity_log.build_report(rows, 30, NOW), "/x")
        self.assertIn("pre_write useful share corrected by the labels: needs a label in no proxy verdict", text)


class LabelTests(LogCase):
    def label(self, *words, env=None):
        return subprocess.run([sys.executable, SCRIPT, "label"] + list(words), capture_output=True, text=True,
                              env=env or self.env, timeout=20)

    def test_a_label_is_appended_for_a_known_event(self):
        self.show()
        event_id = self.events("show")[0]["id"]
        proc = self.label(event_id, "noise")
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))
        last = self.rows()[-1]
        self.assertEqual((last["hook"], last["of"], last["lab"]), ("label", event_id, "noise"))
        self.assertEqual(os.stat(os.path.join(self.log, activity_log.LOG_NAME)).st_mode & 0o777, 0o600)

    def test_an_unknown_event_is_refused(self):
        self.show()
        proc = self.label("deadbeef", "useful")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("UNKNOWN_EVENT", proc.stderr)
        self.assertEqual(len(self.rows()), 1)

    def test_a_verdict_other_than_useful_or_noise_is_refused(self):
        self.show()
        proc = self.label(self.events("show")[0]["id"], "great")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(len(self.rows()), 1)

    def test_a_label_changes_the_next_report(self):
        self.write("draft")
        self.write("draft")
        hold = self.events("pre_write")[0]
        before = activity_log.build_report(self.rows(), 30, time.time())
        self.assertEqual(before["noise_signals"][0]["label"], [hold["id"]])
        self.label(hold["id"], "noise")
        after = activity_log.build_report(self.rows(), 30, time.time())
        self.assertEqual(after["noise_signals"][0]["label"], [])
        self.assertEqual(after["label_agreement"], {"labels": 1, "with_proxy": 1, "agree": 1})

    def test_nothing_is_written_while_logging_is_off(self):
        self.show()
        event_id = self.events("show")[0]["id"]
        proc = self.label(event_id, "noise", env=dict(self.env, RUMBO_LOG="0"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("LOG_OFF", proc.stderr)
        self.assertEqual(len(self.rows()), 1)


if __name__ == "__main__":
    unittest.main()
