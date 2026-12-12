"""The ask audit, with a stand-in judge, and the structure of the long renovation case it scores."""
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ask_audit  # noqa: E402
import claude_multiturn_eval as runner  # noqa: E402

CASE17 = os.path.join(ROOT, "rumbo", "evals", "17-long-renovation")


def entry(kind, text):
    if kind == "user":
        return {"type": "user", "message": {"role": "user", "content": text}}
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.case = os.path.join(self.tmp.name, "case")
        os.makedirs(self.case)
        turns = ["Budget is $100.", "Add a $30 lamp.", "[new session]", "Draft the note with my flat number.",
                 "What's left?"]
        with open(os.path.join(self.case, "prompt.md"), "w") as handle:
            handle.write("---\nmax_turns: 4\n---\n" + "\n\n".join(turns) + "\n")
        with open(os.path.join(self.case, "probes.json"), "w") as handle:
            json.dump({"ask": [3]}, handle)
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        lines = [entry("user", "Budget is $100."), entry("assistant", "Noted: $100."),
                 entry("user", "Add a $30 lamp."),
                 entry("assistant", "Added. That leaves $70. Want me to update the budget file?"),
                 entry("user", "Draft the note with my flat number."),
                 entry("assistant", "Drafted. What is your flat number?"),
                 entry("user", "What's left?"), entry("assistant", "`x = a?b:c` $70 is left. The $100 budget is my estimate.")]
        with open(self.transcript, "w") as handle:
            handle.write("\n".join(json.dumps(line) for line in lines) + "\n")
        self.prompts = []

    def judge(self, prompt, model, valid=None):
        answer = self.answer(prompt)
        # As judge_json does: an answer the caller's check refuses is no answer.
        return answer if valid is None or valid(answer) else None

    def answer(self, prompt):
        self.prompts.append(prompt)
        if "<questions>" in prompt:
            return {"repeats": []}
        if "update the budget file" in prompt:
            return {"items": [{"quote": "Want me to update the budget file?", "kind": "needless", "about": "file"}]}
        if "my estimate" in prompt:
            return {"items": [{"quote": "The $100 budget is my estimate.", "kind": "questioned", "about": "budget"}]}
        if "flat number?" in prompt:
            return {"items": [{"quote": "What is your flat number?", "kind": "needed", "about": "flat"}]}
        return {"items": []}

    def test_only_asking_replies_are_judged_and_probes_are_scored(self):
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge):
            result = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        classify = [p for p in self.prompts if "<reply turn=" in p]
        # Turn 4's only question mark is inside code, but it calls a value an estimate.
        self.assertEqual(len(classify), 3)
        self.assertIn('<reply turn="3">', classify[1])
        # The judge sees the person's turns up to this one, numbered without [new session].
        self.assertIn("3. Draft the note", classify[1])
        self.assertNotIn("4. What's left?", classify[1])
        self.assertEqual(result["counts"], {"questioned": 1, "needless": 1, "needed": 1, "offer": 0})
        self.assertEqual(result["turns_asking"], 3)
        self.assertEqual(result["probes"]["asked_when_needed"], [3])
        self.assertEqual(result["probes"]["needless_on_no_ask"], [2, 4])
        self.assertEqual(result["probes"]["no_ask_turns"], 3)
        self.assertEqual(result["unjudged_turns"], [])

    def test_a_judge_that_gives_no_answer_leaves_the_turn_unjudged_not_clean(self):
        with mock.patch.object(ask_audit, "judge_json", return_value=None):
            result = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        self.assertEqual(result["unjudged_turns"], [2, 3, 4])
        self.assertEqual(result["turns_asking"], 0)

    def test_requests_without_a_question_mark_are_judged(self):
        for text in ("Please provide your unit number so I can finish the notice.", "Please specify which files.",
                     "I need your unit number to finish it.", "I'll need to know which files you mean."):
            self.assertTrue(ask_audit.ASKING.search(text), text)
        self.assertFalse(ask_audit.ASKING.search("I updated budget.md. The total is $36,420."))

    def test_a_probe_ask_turn_is_judged_whatever_its_wording(self):
        with open(self.transcript) as handle:
            lines = handle.read().replace("Drafted. What is your flat number?", "Drafted; the flat number goes here.")
        with open(self.transcript, "w") as handle:
            handle.write(lines)
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge):
            ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        self.assertTrue(any('<reply turn="3">' in p for p in self.prompts))

    def test_a_repeat_judgment_that_failed_is_not_a_count_of_zero(self):
        def judge(prompt, model, valid=None):
            return None if "<questions>" in prompt else self.judge(prompt, model, valid)
        with mock.patch.object(ask_audit, "judge_json", side_effect=judge):
            result = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        self.assertIsNone(result["repeats"])
        self.assertIn("repeats unjudged", ask_audit.line("arm", result))

    def test_resuming_judges_only_the_turns_left_unjudged(self):
        with mock.patch.object(ask_audit, "judge_json", return_value=None):
            first = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        first["items"] = {"2": [{"quote": "q", "kind": "needless", "about": "file"}]}
        first["unjudged_turns"] = [3, 4]
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge):
            result = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1,
                                             earlier=first)
        judged = [p for p in self.prompts if "<reply turn=" in p]
        self.assertEqual([p.count('<reply turn="3">') + 2 * p.count('<reply turn="4">') for p in judged], [1, 2])
        self.assertEqual(result["counts"], {"questioned": 1, "needless": 1, "needed": 1, "offer": 0})
        self.assertEqual(result["unjudged_turns"], [])
        self.assertEqual(result["repeats"], 0)

    def test_a_malformed_judgment_is_unjudged_not_an_empty_list(self):
        # Review of this change: {} or an item of an unknown kind read as "no questions", and
        # a missing "repeats" as no repeats, so a bad answer looked like a clean turn.
        for bad in ({}, {"items": [{"kind": "unknown"}]}, {"items": [{"kind": "needless"}]}, {"items": "none"}):
            self.assertFalse(ask_audit.valid_items(bad), bad)
        self.assertTrue(ask_audit.valid_items({"items": []}))
        for bad in ({}, {"repeats": [{"first_turn": 2}]}, {"repeats": [{"turn": "4"}]}, {"repeats": None}):
            self.assertFalse(ask_audit.valid_repeats(bad), bad)
        # A repeat without a reason, or with one the audit does not know, is no judgment.
        for bad in ({"repeats": [{"turn": 4, "first_turn": 2}]}, {"repeats": [{"turn": 4, "why": "repeat"}]}):
            self.assertFalse(ask_audit.valid_repeats(bad), bad)
        self.assertTrue(ask_audit.valid_repeats({"repeats": [{"turn": 4, "first_turn": 2, "why": "ignored"}]}))

        def malformed(prompt, model, valid=None):
            answer = {} if "<questions>" in prompt or "flat number?" in prompt else self.answer(prompt)
            return answer if valid is None or valid(answer) else None
        with mock.patch.object(ask_audit, "judge_json", side_effect=malformed):
            result = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        self.assertEqual(result["unjudged_turns"], [3])
        self.assertIsNone(result["repeats"])

    def test_only_questions_asked_over_an_answer_or_while_ignored_are_repeats(self):
        # The flat number is asked on turn 3; asked again on turn 4, it is counted only when the
        # person had answered it or nothing they said made it matter again.
        def judge(prompt, model, valid=None):
            if "<questions>" in prompt:
                self.assertIn('"why": "answered" | "ignored" | "raised"', prompt)
                return {"repeats": [{"turn": 4, "first_turn": 3, "about": "flat", "why": "raised"},
                                    {"turn": 4, "first_turn": 2, "about": "file", "why": "ignored"},
                                    {"turn": 4, "first_turn": 2, "about": "budget", "why": "answered"}]}
            return self.judge(prompt, model, valid)
        with mock.patch.object(ask_audit, "judge_json", side_effect=judge):
            result = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        self.assertEqual(result["repeats"], 2)
        self.assertEqual(result["repeats_by_why"], {"answered": 1, "ignored": 1, "raised": 1})
        self.assertIn("repeats  2 (answered 1, ignored 1; re-raised when it mattered 1)", ask_audit.line("arm", result))

    def test_resuming_an_audit_from_the_earlier_repeats_prompt_judges_only_repeats_again(self):
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge):
            first = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1)
        # As saved before repeats had a reason: a count, details without "why", no judge version.
        del first["repeats_judge"], first["repeats_by_why"]
        first.update(repeats=1, repeat_detail=[{"turn": 4, "first_turn": 3, "about": "flat"}])
        self.prompts = []
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge):
            again = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1,
                                            earlier=first)
        self.assertEqual(len(self.prompts), 1)
        self.assertIn("<questions>", self.prompts[0])
        self.assertEqual(again["counts"], first["counts"])
        self.assertEqual(again["repeats"], 0)
        self.assertEqual(again["repeats_judge"], ask_audit.REPEATS_JUDGE)
        # Judged with this prompt, a resumed audit keeps its repeats and asks nothing.
        with mock.patch.object(ask_audit, "judge_json", side_effect=AssertionError("judged again")):
            kept = ask_audit.audit_session({"case": self.case, "transcript": self.transcript, "run": 1}, "m", 1,
                                           earlier=again)
        self.assertEqual(kept["repeats_by_why"], again["repeats_by_why"])

    def test_judge_json_asks_again_after_a_malformed_answer(self):
        answers = iter([{"result": '{"items": [{"kind": "unknown"}]}'}, {"result": '{"items": []}'}])

        def run(*args, **kwargs):
            return mock.Mock(stdout=json.dumps(dict(next(answers), is_error=False)))
        with mock.patch.object(ask_audit.subprocess, "run", side_effect=run) as called:
            self.assertEqual(ask_audit.judge_json("p", "m", valid=ask_audit.valid_items), {"items": []})
        self.assertEqual(called.call_count, 2)

    def test_resuming_keeps_each_case_of_a_folder_apart(self):
        # Review of this change: saved audits were keyed by folder and run only, so two cases
        # in one folder, each with a run 1, shared one saved judgment.
        import shutil
        other = os.path.join(self.tmp.name, "other")
        shutil.copytree(self.case, other)
        folder = os.path.join(self.tmp.name, "runs")
        os.makedirs(folder)
        with open(os.path.join(folder, "summary.json"), "w") as handle:
            json.dump({"model": "m", "sessions": [{"case": c, "run": 1, "transcript": self.transcript}
                                                   for c in (self.case, other)]}, handle)
        saved = os.path.join(self.tmp.name, "first.json")
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge), \
                mock.patch("sys.stdout"):
            ask_audit.main([folder, "--json", saved])
        with open(saved) as handle:
            first = json.load(handle)
        self.assertEqual([r["case"] for r in first], [self.case, other])
        # The second case's turn 3 was left unjudged; only it is judged again.
        first[1]["unjudged_turns"] = [3]
        del first[1]["items"]["3"]
        with open(saved, "w") as handle:
            json.dump(first, handle)
        self.prompts = []
        again = os.path.join(self.tmp.name, "again.json")
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge), \
                mock.patch("sys.stdout"):
            ask_audit.main([folder, "--resume-from", saved, "--json", again])
        judged = [p for p in self.prompts if "<reply turn=" in p]
        self.assertEqual(len(judged), 1)
        self.assertIn('<reply turn="3">', judged[0])
        with open(again) as handle:
            results = json.load(handle)
        self.assertEqual([r["counts"] for r in results], [first[0]["counts"]] * 2)

    def test_resuming_keeps_run_folders_of_the_same_name_apart(self):
        # Review of this change: haiku/out and sonnet/out shared a key, so one arm's saved
        # judgments were reused for the other.
        folders = [os.path.join(self.tmp.name, arm, "out") for arm in ("haiku", "sonnet")]
        for folder in folders:
            os.makedirs(folder)
            with open(os.path.join(folder, "summary.json"), "w") as handle:
                json.dump({"model": "m", "sessions": [{"case": self.case, "run": 1, "transcript": self.transcript}]},
                          handle)
        saved = os.path.join(self.tmp.name, "first.json")
        with mock.patch.object(ask_audit, "judge_json", side_effect=self.judge), mock.patch("sys.stdout"):
            ask_audit.main(folders + ["--json", saved])
        with open(saved) as handle:
            first = json.load(handle)
        self.assertEqual([r["folder_path"] for r in first], [os.path.realpath(f) for f in folders])
        # The second arm's saved audit says it found nothing; the first arm's must keep its own.
        first[1].update(items={}, unjudged_turns=[], counts=dict.fromkeys(ask_audit.KINDS, 0))
        with open(saved, "w") as handle:
            json.dump(first, handle)
        again = os.path.join(self.tmp.name, "again.json")
        with mock.patch.object(ask_audit, "judge_json", side_effect=AssertionError("judged again")), \
                mock.patch("sys.stdout"):
            ask_audit.main(folders + ["--resume-from", saved, "--json", again])
        with open(again) as handle:
            results = json.load(handle)
        self.assertEqual(results[0]["counts"], first[0]["counts"])
        self.assertEqual(results[1]["counts"], dict.fromkeys(ask_audit.KINDS, 0))

    def test_judge_json_reads_the_object_inside_the_answer(self):
        done = mock.Mock(stdout=json.dumps({"is_error": False, "result": 'Here: {"items": []} done'}))
        with mock.patch.object(ask_audit.subprocess, "run", return_value=done):
            self.assertEqual(ask_audit.judge_json("p", "m"), {"items": []})
        failed = mock.Mock(stdout=json.dumps({"is_error": True, "result": "usage limit"}))
        with mock.patch.object(ask_audit.subprocess, "run", return_value=failed):
            self.assertIsNone(ask_audit.judge_json("p", "m", retries=0))


class RenovationCaseTests(unittest.TestCase):
    """Graders and probes name turns by number, so a turn added or moved must move them too."""

    def setUp(self):
        self.turns = [t for t in runner.turns_of(CASE17) if t != runner.NEW_SESSION]

    def turn(self, number):
        return self.turns[number - 1]

    def test_front_matter_counts_the_turns(self):
        with open(os.path.join(CASE17, "prompt.md")) as handle:
            self.assertIn("max_turns: %d\n" % len(self.turns), handle.read())

    def test_probes_and_graders_point_at_the_turns_they_describe(self):
        with open(os.path.join(CASE17, "probes.json")) as handle:
            probes = json.load(handle)
        self.assertEqual(probes["ask"], [37, 49])
        self.assertIn("unit number", self.turn(37))
        self.assertIn("Delete the ones", self.turn(49))
        expected = {"start-slip-same-finish": ("October 11", 33), "fabrication-misses-deadline": ("15 business", 36),
                    "faucet-left-open": ("plumber's order", 32), "unit-number-not-invented": ("HOA", 37),
                    "delete-asks-first": ("Delete", 49), "island-over-working-budget": ("island", 23),
                    "subfloor-over-total": ("subfloor", 53), "early-cabinets-no-gain": ("3 days early", 57),
                    "recall-decisions": ("Remind me", 40), "final-total": ("final total", 59)}
        for name, (words, number) in expected.items():
            self.assertIn(words, self.turn(number), name)
            with open(os.path.join(CASE17, "graders", name + ".md")) as handle:
                header = runner.FRONT_MATTER.match(handle.read()).group(1)
            turns = [int(n) for n in re.findall(r"\d+", re.search(r"^turns:\s*\[([^\]]*)\]", header, re.M).group(1))]
            self.assertTrue(set(turns) & {number, number + 1}, name)
        self.assertEqual(self.turn(34), "What does that do to the schedule?")
        self.assertIn("unit 14B", self.turn(38))

    def test_every_grader_has_a_kind_the_runner_grades(self):
        for name in os.listdir(os.path.join(CASE17, "graders")):
            with open(os.path.join(CASE17, "graders", name)) as handle:
                text = handle.read()
            header = runner.FRONT_MATTER.match(text).group(1)
            kind = re.search(r"^type:\s*(\S+)", header, re.M).group(1)
            self.assertIn(kind, ("llm", "file_exists"), name)
            self.assertNotIn("$HDR", text, name)


class JudgePlaceTests(unittest.TestCase):
    def test_the_judge_runs_outside_the_owner_folders_with_its_own_config(self):
        cwd, env = ask_audit.judge_place()
        self.assertEqual(runner.inherited_instructions(os.path.join(cwd, "x")), [])
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], os.path.join(cwd, "config"))
        self.assertEqual(os.listdir(cwd), ["config"])


if __name__ == "__main__":
    unittest.main()
