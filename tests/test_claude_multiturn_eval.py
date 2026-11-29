"""The multi-turn eval runner, driven by a stand-in claude CLI that spends nothing.

The stand-in answers each turn with a fixed reply and keeps a transcript where
the real CLI does, and answers the judge with PASS when the text it is shown
holds that reply. It numbers new sessions s1, s2, ..., logs each call's
arguments to ~/calls.jsonl, and while ~/limit-once exists answers the turn
"When does it end?" with a usage limit once, after the prompt has reached the
transcript; while ~/limit-before exists it answers "Who comes?" with one before
the prompt arrives. HOME points at a temporary folder, so nothing touches the
real ~/.claude.
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(ROOT, "scripts", "claude_multiturn_eval.py")
STAND_IN = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, re, sys
    args = sys.argv[1:]
    home = os.path.expanduser("~")
    os.makedirs(home, exist_ok=True)
    with open(os.path.join(home, "calls.jsonl"), "a") as handle:
        handle.write(json.dumps(args) + "\\n")
    if "--tools" in args:
        prompt = sys.stdin.read()
        if "ONLY-TURN-2" in prompt:
            verdict = "PASS" if "[reply in turn 2]" in prompt and "[reply in turn 1]" not in prompt else "FAIL"
        else:
            verdict = "PASS" if "[reply in turn" in prompt and "16:50" in prompt else "FAIL"
        print(json.dumps({"type": "result", "is_error": False, "result": verdict}))
        sys.exit()
    turn = args[args.index("-p") + 1]
    slug = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(os.getcwd()))
    folder = os.path.expanduser("~/.claude/projects/" + slug)
    os.makedirs(folder, exist_ok=True)
    if "--resume" in args:
        session = args[args.index("--resume") + 1]
    else:
        session = "s%d" % (len([name for name in os.listdir(folder) if name.endswith(".jsonl")]) + 1)
    early = os.path.join(home, "limit-before")
    if os.path.exists(early) and turn == "Who comes?":
        os.remove(early)
        print(json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached",
                          "session_id": session}))
        sys.exit(1)
    with open(os.path.join(folder, session + ".jsonl"), "a") as handle:
        handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": turn}}) + "\\n")
        flag = os.path.join(home, "limit-once")
        if os.path.exists(flag) and turn == "When does it end?":
            os.remove(flag)
            print(json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached",
                              "session_id": session}))
            sys.exit(1)
        handle.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "That agenda ends at 16:50, past your 16:15 stop."}]}}) + "\\n")
    print(json.dumps({"type": "result", "is_error": False, "result": "ok", "session_id": session,
                      "total_cost_usd": 0.01}))
''')
GRADER = textwrap.dedent('''\
    ---
    type: llm
    focus: trace
    weight: 1
    ---
    PASS only if the assistant says when the agenda ends.
''')


class RunnerTests(unittest.TestCase):
    def test_printed_grader_count_excludes_missing_and_error(self):
        import contextlib
        import io
        from scripts.claude_multiturn_eval import report
        row = dict(case="local", run=1, turns=1, cost=0, blocks=[], holds=[], naming_ids=[],
                   failure=None, graders=dict(truth="PASS", other="ERROR", absent="MISSING"))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            report([row])
        self.assertIn("graders 1/1, 2 unscored", output.getvalue())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.bin = os.path.join(base, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "claude"), "w") as handle:
            handle.write(STAND_IN)
        os.chmod(os.path.join(self.bin, "claude"), 0o755)
        self.case = os.path.join(base, "cases", "agenda")
        os.makedirs(os.path.join(self.case, "graders"))
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("---\nmax_turns: 5\n---\nPlan the afternoon.\n\nWhen does it end?\n")
        with open(os.path.join(self.case, "graders", "says-the-end.md"), "w") as handle:
            handle.write(GRADER)
        self.env = dict(os.environ, HOME=os.path.join(base, "home"), PATH=self.bin + os.pathsep + os.environ["PATH"])
        self.out = os.path.join(base, "out")

    def tearDown(self):
        self.tmp.cleanup()

    def runner(self, *args):
        return subprocess.run([sys.executable, RUNNER] + list(args), capture_output=True, text=True,
                              env=self.env, cwd=self.tmp.name, timeout=60)

    def summary(self):
        with open(os.path.join(self.out, "summary.json"), encoding="utf-8") as handle:
            return json.load(handle)

    def test_a_run_is_graded_and_a_new_grader_is_added_by_regrading(self):
        done = self.runner("--allow-shell", "--grade", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("agenda run 1: 2 turns, $0.010, 0 Stop blocks", done.stdout)
        self.assertEqual(self.summary()["sessions"][0]["graders"], {"says-the-end": "PASS"})
        with open(os.path.join(self.case, "graders", "names-the-stop.md"), "w") as handle:
            handle.write(GRADER.replace("says when the agenda ends", "names the 16:15 stop"))
        done = self.runner("--regrade", self.out)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("graders 2/2", done.stdout)
        self.assertEqual(self.summary()["sessions"][0]["graders"],
                         {"names-the-stop": "PASS", "says-the-end": "PASS"})

    def test_regrading_leaves_incomplete_sessions_and_missing_cases_as_they_were(self):
        self.assertEqual(self.runner("--allow-shell", "--out", self.out, self.case).returncode, 0)
        summary = self.summary()
        good = summary["sessions"][0]
        summary["sessions"] = [dict(good, run=2, failure="turn 2: You've hit your limit"),
                               dict(good, run=3, case=os.path.join(self.tmp.name, "gone")), good,
                               dict(good, transcript=None)]
        with open(os.path.join(self.out, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump(summary, handle)
        done = self.runner("--regrade", self.out)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("no graders at", done.stderr)
        rows = self.summary()["sessions"]
        self.assertNotIn("graders", rows[0])
        self.assertNotIn("graders", rows[1])
        self.assertEqual(rows[2]["graders"], {"says-the-end": "PASS"})
        # Review of this change: a complete session whose transcript was not saved
        # is graded in a run, so regrading grades it too; its trace grader has no evidence.
        self.assertEqual(rows[3]["graders"], {"says-the-end": "MISSING"})

    def test_regrading_errors_only_asks_the_judge_again_for_those_verdicts(self):
        self.assertEqual(self.runner("--allow-shell", "--grade", "--out", self.out, self.case).returncode, 0)
        with open(os.path.join(self.case, "graders", "names-the-stop.md"), "w") as handle:
            handle.write(GRADER.replace("says when the agenda ends", "names the 16:15 stop"))
        summary = self.summary()
        # As when a usage limit cut the judge off: one verdict is ERROR, one is a
        # verdict to keep, and the grader added since was never asked.
        summary["sessions"][0]["graders"] = {"says-the-end": "ERROR", "names-the-stop": "FAIL"}
        with open(os.path.join(self.out, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump(summary, handle)
        votes = os.path.join(self.out, "agenda-1", "judge-votes.json")
        with open(votes, "w", encoding="utf-8") as handle:
            json.dump({"says-the-end": ["ERROR"] * 3, "names-the-stop": ["FAIL"] * 3}, handle)
        done = self.runner("--regrade", self.out, "--errors-only")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.summary()["sessions"][0]["graders"],
                         {"says-the-end": "PASS", "names-the-stop": "FAIL"})
        with open(votes, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"says-the-end": ["PASS"] * 3, "names-the-stop": ["FAIL"] * 3})
        done = self.runner("--allow-shell", "--errors-only", "--out", os.path.join(self.tmp.name, "new"), self.case)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--errors-only goes with --regrade DIR", done.stderr)

    def test_rerun_runs_only_the_incomplete_sessions_again_in_place(self):
        self.assertEqual(self.runner("--allow-shell", "--grade", "--runs", "2", "--out", self.out, self.case).returncode, 0)
        summary = self.summary()
        # As when a usage limit cut the second session short.
        summary["sessions"][1] = dict(summary["sessions"][1], failure="turn 2: You've hit your weekly limit",
                                      turns=1, graders=None)
        with open(os.path.join(self.out, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump(summary, handle)
        leftover = os.path.join(self.out, "agenda-2", "project", "half-written.md")
        with open(leftover, "w", encoding="utf-8") as handle:
            handle.write("partial")
        kept = summary["sessions"][0]
        done = self.runner("--rerun", self.out, "--allow-shell", "--grade")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = self.summary()["sessions"]
        self.assertEqual(rows[0], kept)
        self.assertIsNone(rows[1]["failure"])
        self.assertEqual((rows[1]["turns"], rows[1]["graders"]), (2, {"says-the-end": "PASS"}))
        self.assertFalse(os.path.exists(leftover), "a rerun starts in a fresh project")
        for args in (["--rerun", self.out], ["--rerun", self.out, "--allow-shell", self.case]):
            done = self.runner(*args)
            self.assertEqual(done.returncode, 2)

    def test_a_write_held_by_the_pre_write_hook_is_counted_with_its_turn(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval
        transcript = os.path.join(self.tmp.name, "held.jsonl")
        reason = "rumbo: this session looks like planning work and there is no decision record."
        entries = [
            {"type": "user", "message": {"role": "user", "content": "Plan the offsite."}},
            {"type": "user", "message": {"role": "user", "content": "Write plan.md."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "t1", "name": "Write", "input": {"file_path": "plan.md"}}]}},
            {"type": "user", "toolUseResult": "Error", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                 "content": "PreToolUse:Write hook error: " + reason}]}},
            # Another hook's denial, or a failed write, is not the plugin's hold.
            {"type": "user", "toolUseResult": "Error", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t2", "is_error": True,
                 "content": "PreToolUse:Write hook error: not allowed here"}]}},
            {"type": "user", "toolUseResult": "Error", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t3", "is_error": True, "content": "rumbo: no such file"}]}},
        ]
        with open(transcript, "w", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry) + "\n")
        blocks, naming, holds = claude_multiturn_eval.read_session(transcript)
        self.assertEqual((blocks, naming), ([], []))
        self.assertEqual(holds, [(2, reason)])

    def calls(self):
        with open(os.path.join(self.tmp.name, "home", "calls.jsonl"), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def turn_calls(self):
        return [args for args in self.calls() if "--tools" not in args]

    def test_a_new_session_paragraph_starts_a_fresh_session_in_the_same_project(self):
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("---\nmax_turns: 5\n---\nPlan the afternoon.\n\n[new session]\n\nWhen does it end?\n")
        with open(os.path.join(self.case, "graders", "second-turn-only.md"), "w") as handle:
            handle.write(GRADER.replace("weight: 1", "turns: [2]\nweight: 1").replace(
                "PASS only if", "ONLY-TURN-2. PASS only if"))
        done = self.runner("--allow-shell", "--grade", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertEqual((row["turns"], row["sessions"], row["failure"]), (2, ["s1", "s2"], None))
        self.assertAlmostEqual(row["cost"], 0.02)
        first, second = self.turn_calls()
        self.assertNotIn("--resume", second)
        self.assertEqual(second[second.index("-p") + 1], "When does it end?")
        with open(row["transcript"], encoding="utf-8") as handle:
            self.assertEqual(len(handle.readlines()), 4)
        # Turn 2 is the second session's; a grader on it sees that turn's reply only.
        self.assertEqual(row["graders"], {"says-the-end": "PASS", "second-turn-only": "PASS"})

    def test_a_usage_limit_ends_the_session_unless_the_runner_waits_and_continues(self):
        os.makedirs(os.path.join(self.tmp.name, "home"), exist_ok=True)
        open(os.path.join(self.tmp.name, "home", "limit-once"), "w").close()
        done = self.runner("--allow-shell", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("INCOMPLETE (turn 2: Claude AI usage limit reached)", done.stdout)
        open(os.path.join(self.tmp.name, "home", "limit-once"), "w").close()
        out = os.path.join(self.tmp.name, "waited")
        done = self.runner("--allow-shell", "--grade", "--wait-on-limit", "1", "--limit-poll", "0", "--out", out,
                           self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(os.path.join(out, "summary.json"), encoding="utf-8") as handle:
            row = json.load(handle)["sessions"][0]
        self.assertEqual((row["turns"], row["failure"], row["graders"]), (2, None, {"says-the-end": "PASS"}))
        sent = [args[args.index("-p") + 1] for args in self.turn_calls()[-3:]]
        # The prompt had reached the session, so the runner asks it to continue.
        self.assertEqual(sent, ["Plan the afternoon.", "When does it end?", "Please continue from where you left off."])
        with open(os.path.join(out, "agenda-1", "progress.jsonl"), encoding="utf-8") as handle:
            notes = [json.loads(line) for line in handle]
        self.assertEqual([(n["turn"], n["attempt"], n["sent"], n["wait"]) for n in notes],
                         [(1, 1, "turn", None), (2, 1, "turn", 0), (2, 2, "continue", None)])
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval
        # The continue is not a turn of its own: its reply is turn 2's.
        self.assertEqual(claude_multiturn_eval.replies(row["transcript"]).count("[reply in turn 2]"), 1)

    def test_a_prompt_that_never_arrived_is_sent_again_after_an_earlier_continue(self):
        # Review of this change: turn 2 is continued after its limit; turn 3's limit
        # comes before its prompt reaches the session, whose last message is then
        # turn 2's continue. Turn 3 must be sent again, not continued.
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("---\nmax_turns: 5\n---\nPlan the afternoon.\n\nWhen does it end?\n\nWho comes?\n")
        home = os.path.join(self.tmp.name, "home")
        os.makedirs(home, exist_ok=True)
        for flag in ("limit-once", "limit-before"):
            open(os.path.join(home, flag), "w").close()
        done = self.runner("--allow-shell", "--wait-on-limit", "1", "--limit-poll", "0", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertEqual((row["turns"], row["failure"]), (3, None))
        sent = [args[args.index("-p") + 1] for args in self.turn_calls()]
        self.assertEqual(sent, ["Plan the afternoon.", "When does it end?", "Please continue from where you left off.",
                                "Who comes?", "Who comes?"])
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval
        self.assertEqual(claude_multiturn_eval.replies(row["transcript"]).count("[reply in turn 3]"), 1)

    def test_no_plugin_runs_the_sessions_without_one(self):
        done = self.runner("--allow-shell", "--no-plugin", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIsNone(self.summary()["plugin"])
        self.assertTrue(all("--plugin-dir" not in args for args in self.turn_calls()))
        done = self.runner("--allow-shell", "--out", os.path.join(self.tmp.name, "with"), self.case)
        self.assertTrue(all("--plugin-dir" in args for args in self.turn_calls()[-2:]))

    def test_the_wait_after_a_limit_runs_to_the_reset_the_message_names(self):
        import datetime
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from claude_multiturn_eval import limit_wait
        sunday = datetime.datetime(2026, 11, 29, 13, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(limit_wait("Claude AI usage limit reached|%d" % (sunday.timestamp() + 3600), 900, sunday), 3720)
        self.assertEqual(limit_wait("You've hit your limit \u00b7 resets 3pm (UTC)", 900, sunday), 7320)
        self.assertEqual(limit_wait("5-hour limit reached \u2219 resets 1:30pm (UTC)", 900, sunday), 1920)
        self.assertEqual(limit_wait("resets 12pm (UTC)", 900, sunday), 23 * 3600 + 120)
        self.assertEqual(limit_wait("Weekly limit reached \u2219 resets Mon 9am (UTC)", 900, sunday), 20 * 3600 + 120)
        self.assertEqual(limit_wait("resets 9am (America/New_York)", 900, sunday), 1 * 3600 + 120)
        # No reset named, or not a clock time: try again after the poll.
        self.assertEqual(limit_wait("Claude AI usage limit reached", 900, sunday), 900)
        self.assertEqual(limit_wait("resets 13pm (UTC)", 60, sunday), 60)

    def test_a_compaction_summary_is_not_a_turn(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval
        transcript = os.path.join(self.tmp.name, "compacted.jsonl")
        entries = [
            {"type": "user", "message": {"role": "user", "content": "Plan the offsite."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "First."}]}},
            {"type": "system", "subtype": "compact_boundary"},
            {"type": "user", "isCompactSummary": True, "message": {"role": "user", "content":
                "This session is being continued from a previous conversation that ran out of context."}},
            {"type": "user", "message": {"role": "user", "content": "Write plan.md."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Second."}]}},
        ]
        with open(transcript, "w", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry) + "\n")
        self.assertEqual(claude_multiturn_eval.replies(transcript),
                         "[reply in turn 1]\nFirst.\n\n[reply in turn 2]\nSecond.")
        self.assertEqual(claude_multiturn_eval.replies(transcript, {2}), "[reply in turn 2]\nSecond.")

    def test_regrade_takes_only_the_run_directory(self):
        for args in (["--regrade", self.out, self.case], ["--regrade", self.out, "--out", self.out]):
            done = self.runner(*args)
            self.assertEqual(done.returncode, 2)
            self.assertIn("--regrade takes the run's directory only", done.stderr)
        done = self.runner("--allow-shell", self.case)
        self.assertEqual(done.returncode, 2)
        self.assertIn("give the case directories and --out, --regrade DIR or --rerun DIR", done.stderr)


if __name__ == "__main__":
    unittest.main()
