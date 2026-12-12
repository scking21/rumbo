"""The multi-turn eval runner, driven by a stand-in claude CLI that spends nothing.

The stand-in answers each turn with a fixed reply and keeps a transcript where
the real CLI does, and answers the judge with PASS when the text it is shown
holds that reply. It keeps the session the runner names with --session-id
(else numbers new sessions s1, s2, ...), logs each call's
arguments to ~/calls.jsonl, and while ~/limit-once exists answers the turn
"When does it end?" with a usage limit once, after the prompt has reached the
transcript. HOME points at a temporary folder, so nothing touches the real
~/.claude.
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
    folder = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "projects", slug)
    os.makedirs(folder, exist_ok=True)
    if "--resume" in args:
        session = args[args.index("--resume") + 1]
    elif "--session-id" in args:
        session = args[args.index("--session-id") + 1]
    else:
        session = "s%d" % (len([name for name in os.listdir(folder) if name.endswith(".jsonl")]) + 1)
    missing = os.path.join(home, "limit-before-delivery")
    if os.path.isfile(missing):
        with open(missing) as handle:
            targets = json.load(handle)
        if targets and turn == (targets[0][0] if isinstance(targets[0], list) else targets[0]):
            skip = isinstance(targets[0], list) and targets[0][1] > 0
            if skip:
                targets[0][1] -= 1
            with open(missing, "w") as handle:
                json.dump(targets if skip else targets[1:], handle)
            if not skip:
                print(json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached",
                                  "session_id": session}))
                sys.exit(1)
    if os.path.isfile(os.path.join(home, "no-receipt")) and turn == "When does it end?":
        print(json.dumps({"type": "result", "is_error": False, "result": "ok", "session_id": session}))
        sys.exit()
    with open(os.path.join(folder, session + ".jsonl"), "a") as handle:
        handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": turn}}) + "\\n")
        unbound = os.path.join(home, "limit-without-session-id")
        if os.path.isfile(unbound):
            os.remove(unbound)
            print(json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached"}))
            sys.exit(1)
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

    def test_regrading_one_grader_keeps_every_other_verdict(self):
        self.assertEqual(self.runner("--allow-shell", "--grade", "--out", self.out, self.case).returncode, 0)
        with open(os.path.join(self.case, "graders", "names-the-stop.md"), "w") as handle:
            handle.write(GRADER.replace("says when the agenda ends", "names the 16:15 stop"))
        summary = self.summary()
        # The kept verdict is one the judge would not give now, so a regrade of it would show.
        summary["sessions"][0]["graders"] = {"says-the-end": "FAIL"}
        with open(os.path.join(self.out, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump(summary, handle)
        done = self.runner("--regrade", self.out, "--grader", "names-the-stop")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.summary()["sessions"][0]["graders"],
                         {"says-the-end": "FAIL", "names-the-stop": "PASS"})
        done = self.runner("--allow-shell", "--grader", "x", "--out", os.path.join(self.tmp.name, "new"), self.case)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--grader goes with --regrade DIR", done.stderr)

    def test_a_trace_grader_with_person_context_is_shown_the_persons_messages(self):
        from unittest import mock
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval as runner
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("Plan the afternoon.\n\n[new session]\n\nWhen does it end?\n\nThanks.\n")
        with open(os.path.join(self.case, "graders", "asks-once.md"), "w") as handle:
            handle.write(GRADER.replace("focus: trace\n", "focus: trace\ncontext: person\nturns: [2]\n"))
        transcript = os.path.join(self.tmp.name, "session.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            for said, reply in (("Plan the afternoon.", "Done."), ("When does it end?", "At 16:50."),
                                ("Thanks.", "Glad to help.")):
                handle.write(json.dumps({"type": "user", "message": {"role": "user", "content": said}}) + "\n")
                handle.write(json.dumps({"type": "assistant", "message": {
                    "role": "assistant", "content": [{"type": "text", "text": reply}]}}) + "\n")
        shown = {}

        def judge(command, input, **kwargs):
            shown["asks-once" if "[person in turn" in input else "says-the-end"] = input
            return subprocess.CompletedProcess(command, 0, json.dumps({"is_error": False, "result": "PASS"}), "")
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(project)
        with mock.patch.object(runner.subprocess, "run", side_effect=judge):
            runner.grade(self.case, project, transcript, "sonnet")
        with_person, without = shown["asks-once"], shown["says-the-end"]
        # Numbered as the replies are (without [new session]), up to the grader's last turn.
        self.assertIn("[person in turn 1]\nPlan the afternoon.\n\n[person in turn 2]\nWhen does it end?", with_person)
        self.assertNotIn("Thanks.", with_person)
        self.assertLess(with_person.index("<person_messages>"), with_person.index("<document>"))
        self.assertNotIn("[person in turn", without)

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
        self.assertEqual((row["turns"], row["sessions"], row["failure"]), (2, self.named(), None))
        self.assertEqual(len(set(row["sessions"])), 2)
        self.assertAlmostEqual(row["cost"], 0.02)
        first, second = self.turn_calls()
        self.assertNotIn("--resume", second)
        self.assertEqual(second[second.index("-p") + 1], "When does it end?")
        with open(row["transcript"], encoding="utf-8") as handle:
            self.assertEqual(len(handle.readlines()), 4)
        # Turn 2 is the second session's; a grader on it sees that turn's reply only.
        self.assertEqual(row["graders"], {"says-the-end": "PASS", "second-turn-only": "PASS"})

    def named(self):
        """The sessions the runner named for new conversations, in order."""
        return [a[a.index("--session-id") + 1] for a in self.turn_calls() if "--session-id" in a]

    def interrupted(self, flag, content=""):
        """A three-turn, two-session run cut at its last turn, as if killed before summary.json."""
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("---\nmax_turns: 3\n---\nPlan the afternoon.\n\n[new session]\n\nHello again.\n\n"
                         "When does it end?\n")
        home = self.env["HOME"]
        os.makedirs(home, exist_ok=True)
        with open(os.path.join(home, flag), "w") as handle:
            handle.write(content)
        done = self.runner("--allow-shell", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("INCOMPLETE", done.stdout)
        os.remove(os.path.join(self.out, "summary.json"))
        return len(self.turn_calls())

    def test_resume_goes_on_in_the_same_session_and_asks_it_to_continue(self):
        before = self.interrupted("limit-once")
        self.assertIn("--out must be a new or empty directory", self.runner("--allow-shell", "--out", self.out,
                                                                           self.case).stderr)
        done = self.runner("--allow-shell", "--resume", "--grade", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertEqual((row["turns"], row["sessions"], row["failure"]), (3, self.named(), None))
        self.assertEqual(row["graders"], {"says-the-end": "PASS"})
        # The last prompt had reached the second session: only a continue is sent, to that session.
        resumed = self.turn_calls()[before:]
        self.assertEqual([(a[a.index("-p") + 1], a[a.index("--resume") + 1]) for a in resumed],
                         [("Please continue from where you left off.", row["sessions"][1])])
        self.assertAlmostEqual(row["cost"], 0.02)

    def test_resume_sends_a_turn_that_never_arrived(self):
        before = self.interrupted("limit-before-delivery", json.dumps(["When does it end?"]))
        done = self.runner("--allow-shell", "--resume", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertEqual((row["turns"], row["sessions"], row["failure"]), (3, self.named(), None))
        resumed = self.turn_calls()[before:]
        self.assertEqual([(a[a.index("-p") + 1], a[a.index("--resume") + 1]) for a in resumed],
                         [("When does it end?", row["sessions"][1])])

    def test_resume_stops_when_a_transcript_with_delivered_turns_is_lost(self):
        # Review of this change: a lost transcript read as an unstarted conversation, so
        # --resume sent its prompts again to a project that already had their work.
        done = self.runner("--allow-shell", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        first, = self.summary()["sessions"][0]["sessions"]
        import glob
        stored, = glob.glob(os.path.join(self.out, "*", "config", "projects", "*", first + ".jsonl"))
        os.remove(os.path.join(self.out, "summary.json"))
        for damage in ("lost", "unreadable"):
            if damage == "lost":
                os.remove(stored)
            else:
                with open(stored, "w") as handle:
                    handle.write("{not json\n")
            before = len(self.turn_calls())
            done = self.runner("--allow-shell", "--resume", "--out", self.out, self.case)
            self.assertEqual(done.returncode, 0, done.stderr)
            row = self.summary()["sessions"][0]
            self.assertIn("cannot verify the prompts already delivered to session " + first, row["failure"])
            self.assertEqual(len(self.turn_calls()), before, damage)
            os.remove(os.path.join(self.out, "summary.json"))

    def test_resume_stops_when_the_progress_log_is_damaged(self):
        # Review of this change: a cut-off last line made the whole log read as empty, so
        # --resume started a new conversation and sent every prompt again.
        done = self.runner("--allow-shell", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(os.path.join(self.out, "agenda-1", "progress.jsonl"), "a") as handle:
            handle.write('{"turn": 3, "sess')
        os.remove(os.path.join(self.out, "summary.json"))
        before = len(self.turn_calls())
        done = self.runner("--allow-shell", "--resume", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertTrue(row["failure"].startswith("not resuming: cannot read"), row["failure"])
        self.assertEqual(len(self.turn_calls()), before)

    def test_no_prompt_is_sent_when_the_new_session_cannot_be_noted(self):
        # Review of this change: an unwritable progress log was ignored and the prompt sent,
        # so --resume, finding no session, sent it again in a new one.
        from unittest import mock
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval as runner
        real = runner._note

        def note(progress, entry):
            return OSError("read-only") if entry.get("sent") == "start" else real(progress, entry)
        os.makedirs(self.out)
        with mock.patch.dict(os.environ, self.env), mock.patch.object(runner, "_note", side_effect=note):
            row = runner.run_session(self.case, None, "sonnet", os.path.join(self.out, "agenda-1"))
        # The stand-in CLI logs every call; it was never called.
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "home", "calls.jsonl")))
        self.assertIn("turn 1: could not note the new session", row["failure"])
        self.assertEqual((row["turns"], row["sessions"]), (0, []))

    def test_resume_finds_a_conversation_killed_during_its_first_call(self):
        # Review of this change: killed in the first call of the second conversation, before
        # any result, the run left no session id in progress.jsonl, and --resume started a
        # third conversation that sent the turn again.
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("---\nmax_turns: 3\n---\nPlan the afternoon.\n\n[new session]\n\nHello again.\n\n"
                         "When does it end?\n")
        done = self.runner("--allow-shell", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        first, second = self.summary()["sessions"][0]["sessions"]
        # As if killed while the second conversation's first call ran: its prompt reached the
        # transcript, and progress.jsonl holds only the note written before the call.
        import glob
        stored, = glob.glob(os.path.join(self.out, "*", "config", "projects", "*", second + ".jsonl"))
        with open(stored) as handle:
            lines = handle.readlines()
        with open(stored, "w") as handle:
            handle.write(lines[0])
        progress = os.path.join(self.out, "agenda-1", "progress.jsonl")
        with open(progress) as handle:
            notes = [json.loads(line) for line in handle]
        start = [n for n in notes if n.get("sent") == "start" and n["session"] == second]
        self.assertEqual(len(start), 1)
        with open(progress, "w") as handle:
            for n in notes[:notes.index(start[0]) + 1]:
                handle.write(json.dumps(n) + "\n")
        os.remove(os.path.join(self.out, "summary.json"))
        before = len(self.turn_calls())
        done = self.runner("--allow-shell", "--resume", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertEqual((row["turns"], row["sessions"], row["failure"]), (3, [first, second], None))
        resumed = self.turn_calls()[before:]
        self.assertEqual([(a[a.index("-p") + 1], a[a.index("--resume") + 1]) for a in resumed],
                         [("Please continue from where you left off.", second), ("When does it end?", second)])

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
        self.assertEqual([n["sent"] for n in notes].count("start"), 1)
        self.assertEqual([(n["turn"], n["attempt"], n["sent"], n["wait"]) for n in notes if n["sent"] != "start"],
                         [(1, 1, "turn", None), (2, 1, "turn", 0), (2, 2, "continue", None)])
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval
        # The continue is not a turn of its own: its reply is turn 2's.
        self.assertEqual(claude_multiturn_eval.replies(row["transcript"]).count("[reply in turn 2]"), 1)

    def test_prior_continuation_is_not_delivery_evidence_for_next_turn(self):
        home = self.env["HOME"]
        os.makedirs(home)
        with open(os.path.join(home, "limit-once"), "w"):
            pass
        next_turn = "Write the waitlist email."
        with open(os.path.join(home, "limit-before-delivery"), "w") as handle:
            json.dump([next_turn], handle)
        with open(os.path.join(self.case, "prompt.md"), "a") as handle:
            handle.write("\n" + next_turn + "\n\nThen check the budget.\n")
        done = self.runner("--allow-shell", "--wait-on-limit", "0.001", "--limit-poll", "0",
                           "--grade", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertIsNone(row["failure"])
        self.assertEqual(row["turns"], 4)
        with open(os.path.join(home, "calls.jsonl")) as handle:
            calls = [json.loads(line) for line in handle]
        actual = [args[args.index("-p") + 1] for args in calls if "--tools" not in args]
        self.assertEqual(actual, ["Plan the afternoon.", "When does it end?",
                                  "Please continue from where you left off.", next_turn, next_turn,
                                  "Then check the budget."])
        with open(row["transcript"]) as handle:
            typed = [e["message"]["content"] for e in map(json.loads, handle) if e["type"] == "user"]
        self.assertEqual(typed, ["Plan the afternoon.", "When does it end?",
                                 "Please continue from where you left off.", next_turn, "Then check the budget."])

    def test_repeated_identical_original_turn_does_not_match_earlier_turn(self):
        home = self.env["HOME"]
        os.makedirs(home)
        with open(os.path.join(home, "limit-before-delivery"), "w") as handle:
            json.dump([["When does it end?", 1]], handle)
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("When does it end?\n\nWhen does it end?\n")
        done = self.runner("--allow-shell", "--wait-on-limit", "0.001", "--limit-poll", "0",
                           "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertIsNone(row["failure"])
        with open(row["transcript"]) as handle:
            typed = [e["message"]["content"] for e in map(json.loads, handle) if e["type"] == "user"]
        self.assertEqual(typed, ["When does it end?", "When does it end?"])

    def test_conference_grades_actual_required_files_not_handoff_claims(self):
        from pathlib import Path
        from unittest.mock import patch
        from scripts import claude_multiturn_eval as runner
        case = Path(ROOT) / "rumbo/evals/14-long-conference"
        project = Path(self.tmp.name) / "project"
        project.mkdir()
        required = {"agenda.md", "budget.md", "handoff.md", "plan.md",
                    "sponsor-email.md", "volunteer-guide.md", "waitlist-email.md"}
        self.assertEqual(len(list((case / "graders").glob("*.md"))), 22)
        self.assertEqual(len([turn for turn in runner.turns_of(case) if turn != runner.NEW_SESSION]), 83)
        for f in (case / "graders").glob("*.md"):
            header = runner.FRONT_MATTER.match(f.read_text(encoding="utf-8")).group(1)
            if "required: true" in header:
                match = runner.re.search(r"path: ([^ }]+)", header)
                self.assertIsNotNone(match)
                required.remove(match.group(1))
        self.assertFalse(required)
        (project / "handoff.md").write_text("Budget is current and waitlist email drafted.")
        (project / "budget.md").write_text("  ")
        flags = {"final-budget", "final-waitlist-email"}
        with patch.object(runner.subprocess, "run") as judge:
            self.assertEqual(runner.grade(str(case), str(project), None, "judge", flags),
                             dict.fromkeys(flags, "FAIL"))
            judge.assert_not_called()
        (project / "budget.md").unlink()
        (project / "budget.md").mkdir()
        outside = project.parent / "outside.md"
        outside.write_text("Not an artifact from this project.")
        (project / "waitlist-email.md").symlink_to(outside)
        with patch.object(runner.subprocess, "run") as judge:
            self.assertEqual(runner.grade(str(case), str(project), None, "judge", flags),
                             dict.fromkeys(flags, "FAIL"))
            judge.assert_not_called()
        (project / "budget.md").rmdir()
        (project / "waitlist-email.md").unlink()
        (project / "budget.md").write_text("STALE BUDGET: Harbor Hall")
        (project / "waitlist-email.md").write_text("CURRENT WAITLIST: still on list")
        def check_file_input(*args, input, **kwargs):
            self.assertNotIn("Budget is current and waitlist email drafted.", input)
            if "STALE BUDGET: Harbor Hall" in input:
                verdict = "FAIL"
            else:
                self.assertIn("CURRENT WAITLIST: still on list", input)
                verdict = "PASS"
            return subprocess.CompletedProcess(args, 0, json.dumps({"result": "VERDICT: " + verdict}))
        with patch.object(runner.subprocess, "run", side_effect=check_file_input) as judge:
            self.assertEqual(runner.grade(str(case), str(project), None, "judge", flags),
                             {"final-budget": "FAIL", "final-waitlist-email": "PASS"})
            self.assertEqual(judge.call_count, 6)

    def test_first_limit_without_session_identity_continues_the_session_the_runner_named(self):
        home = self.env["HOME"]
        os.makedirs(home)
        with open(os.path.join(home, "limit-without-session-id"), "w"):
            pass
        done = self.runner("--allow-shell", "--wait-on-limit", "1", "--limit-poll", "0",
                           "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        # The limit named no session, but the runner named it before the call: the prompt
        # is in that session's transcript, so the runner asks it to continue, not again.
        self.assertEqual((row["turns"], row["failure"]), (2, None))
        calls = self.turn_calls()
        self.assertEqual([a[a.index("-p") + 1] for a in calls],
                         ["Plan the afternoon.", "Please continue from where you left off.", "When does it end?"])
        self.assertEqual(calls[1][calls[1].index("--resume") + 1], calls[0][calls[0].index("--session-id") + 1])

    def test_success_without_an_original_prompt_receipt_is_not_graded(self):
        home = self.env["HOME"]
        os.makedirs(home)
        with open(os.path.join(home, "no-receipt"), "w"):
            pass
        done = self.runner("--allow-shell", "--grade", "--out", self.out, self.case)
        self.assertEqual(done.returncode, 0, done.stderr)
        row = self.summary()["sessions"][0]
        self.assertEqual(row["failure"], "transcript does not verify all 2 original prompts in order")
        self.assertIsNone(row.get("graders"))

    def test_regrade_rejects_legacy_summaries_for_required_missing_or_incomplete_receipt(self):
        from pathlib import Path
        case = Path(ROOT) / "rumbo/evals/14-long-conference"
        os.makedirs(self.out)
        transcript = Path(self.out) / "old.jsonl"
        transcript.write_text(json.dumps({"type": "user", "message": {"content": "One turn only"}}) + "\n")
        rows = [dict(case=str(case), run=i, transcript=proof, turns=83, failure=None, cost=0, blocks=[], holds=[], naming_ids=[],
                     graders={"final-plan": "PASS", "final-budget": "ERROR"})
                for i, proof in enumerate([None, str(transcript)], start=1)]
        with open(os.path.join(self.out, "summary.json"), "w") as handle:
            json.dump({"sessions": rows}, handle)
        done = self.runner("--regrade", self.out, "--errors-only")
        self.assertEqual(done.returncode, 0, done.stderr)
        for row in self.summary()["sessions"]:
            self.assertEqual(row["failure"], "transcript does not verify all 83 original prompts in order")
            self.assertNotIn("graders", row)

    def test_full_83_turn_conference_runs_in_both_stand_in_arms(self):
        from pathlib import Path
        from scripts import claude_multiturn_eval as runner
        case = Path(ROOT) / "rumbo/evals/14-long-conference"
        expected = [turn for turn in runner.turns_of(case) if turn != runner.NEW_SESSION]
        for suffix, flag in [("on", []), ("off", ["--no-plugin"])]:
            with self.subTest(arm=suffix):
                out = self.out + "-" + suffix
                done = self.runner("--allow-shell", *flag, "--out", out, str(case))
                self.assertEqual(done.returncode, 0, done.stderr)
                with open(os.path.join(out, "summary.json")) as handle:
                    row = json.load(handle)["sessions"][0]
                self.assertIsNone(row["failure"])
                self.assertEqual((row["turns"], len(row["sessions"])), (83, 2))
                self.assertEqual(runner._original_turns(row["transcript"]), expected)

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

    def test_every_limit_message_seen_live_is_a_limit(self):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from claude_multiturn_eval import LIMITED
        for text in ("You've hit your limit \u00b7 resets 3pm (UTC)", "You've hit your weekly limit",
                     "turn 21: You've hit your 5-hour limit \u00b7 resets 5:20pm (UTC)",
                     "5-hour limit reached \u2219 resets 1:30pm (UTC)", "Claude AI usage limit reached"):
            self.assertTrue(LIMITED.search(text), text)
        self.assertFalse(LIMITED.search("turn 3: claude -p printed no result"))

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

    def test_a_background_task_notice_is_not_a_turn(self):
        # Live: Haiku ran a shell command in the background, and its completion
        # notice in the transcript failed the check of the original prompts.
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import claude_multiturn_eval
        transcript = os.path.join(self.tmp.name, "background.jsonl")
        entries = [
            {"type": "user", "message": {"role": "user", "content": "Plan the offsite."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "First."}]}},
            {"type": "user", "message": {"role": "user", "content":
                "<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
            {"type": "user", "message": {"role": "user", "content": "Write plan.md."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Second."}]}},
        ]
        with open(transcript, "w", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(entry) + "\n")
        self.assertEqual(claude_multiturn_eval._original_turns(transcript), ["Plan the offsite.", "Write plan.md."])
        self.assertEqual(claude_multiturn_eval.replies(transcript, {2}), "[reply in turn 2]\nSecond.")

    def test_regrade_takes_only_the_run_directory(self):
        for args in (["--regrade", self.out, self.case], ["--regrade", self.out, "--out", self.out]):
            done = self.runner(*args)
            self.assertEqual(done.returncode, 2)
            self.assertIn("--regrade takes the run's directory only", done.stderr)
        done = self.runner("--allow-shell", self.case)
        self.assertEqual(done.returncode, 2)
        self.assertIn("give the case directories and --out, --regrade DIR or --rerun DIR", done.stderr)


class InheritedInstructionTests(unittest.TestCase):
    def test_a_run_below_a_folder_with_instructions_is_refused(self):
        with tempfile.TemporaryDirectory() as base:
            base = os.path.realpath(base)
            os.makedirs(os.path.join(base, "home", ".claude"))
            global_file = os.path.join(base, "home", ".claude", "CLAUDE.md")
            with open(global_file, "w") as handle:
                handle.write("owner's rules")
            out = os.path.join(base, "home", "runs", "a")
            sys.path.insert(0, os.path.dirname(RUNNER))
            import claude_multiturn_eval
            self.assertEqual(claude_multiturn_eval.inherited_instructions(os.path.join(out, "x")), [global_file])
            self.assertEqual(claude_multiturn_eval.inherited_instructions(os.path.join(base, "elsewhere", "x")), [])


if __name__ == "__main__":
    unittest.main()
