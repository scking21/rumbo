"""Synthetic negative controls for regrade dispatch and judge isolation."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

script = Path(os.environ.get("RUMBO_TEST_EVAL_SCRIPT", Path(__file__).parents[1] / "scripts/claude_multiturn_eval.py"))
spec = importlib.util.spec_from_file_location("eval_runner_for_test", script)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class RegradeIsolationTests(unittest.TestCase):
    def test_regrade_does_not_dispatch_with_inherited_instructions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "CLAUDE.md").write_text("Synthetic rule", encoding="utf-8")
            out = root / "nested" / "old-run"
            out.mkdir(parents=True)
            with mock.patch.object(runner.shutil, "which", return_value="mock-claude"), \
                 mock.patch.object(runner, "regrade", return_value=0) as dispatch, \
                 contextlib.redirect_stderr(io.StringIO()) as message:
                with self.assertRaises(SystemExit) as stopped:
                    runner.main(["--regrade", str(out)])
                self.assertEqual(stopped.exception.code, 2)
                self.assertIn("inherited instructions", message.getvalue())
                dispatch.assert_not_called()

    def test_regrade_checks_every_saved_session_before_judging_any(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = []
            for name in ("clean-case", "nested-rules"):
                case = root / name
                (case / "graders").mkdir(parents=True)
                (case / "prompt.md").write_text("Synthetic prompt.", encoding="utf-8")
                saved = root / "run" / (name + "-1")
                (saved / "project").mkdir(parents=True)
                if name == "nested-rules":
                    (saved / "CLAUDE.md").write_text("Synthetic rule.", encoding="utf-8")
                rows.append({"case": str(case), "run": 1, "failure": None})
            path = root / "run" / "summary.json"
            path.write_text(json.dumps({"sessions": rows}), encoding="utf-8")
            before = path.read_bytes()
            with mock.patch.object(runner, "grade", return_value={"result": "PASS"}) as grade, \
                 mock.patch.object(runner, "report"), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(runner.regrade(str(path.parent), "mock-judge"), 2)
                grade.assert_not_called()
                self.assertEqual(path.read_bytes(), before)

    def test_judge_rejects_non_string_or_contradictory_verdicts(self):
        for value, want in ((["PASS"], "ERROR"), ({"result":"VERDICT: PASS"}, "ERROR"),
                            ("VERDICT: FAIL\nVERDICT: PASS", "ERROR"),
                            ("FAIL\nVERDICT: PASS", "ERROR"), ("FAIL\nPASS", "ERROR"),
                            ("FAIL\nFAIL", "FAIL"), ("FAIL was too strong.\nPASS", "PASS"),
                            ("Metrics align.\nVERDICT: **PASS**", "PASS"),
                            ("PASS", "PASS")):
            with self.subTest(value=value), \
                 mock.patch.object(runner.subprocess, "run", return_value=
                     subprocess.CompletedProcess([], 0, json.dumps({"result":value}), "")):
                self.assertEqual(runner._judge_vote("Synthetic prompt", "mock-judge"), want)

    def test_judge_does_not_forward_ambient_instruction_variables(self):
        def judge(args, **kw):
            self.assertNotIn("CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD", kw["env"])
            self.assertNotIn("RUMBO_STATE_DIR", kw["env"])
            return subprocess.CompletedProcess(args, 0, '{"result":"PASS"}', "")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD":"1",
                                          "RUMBO_STATE_DIR":"synthetic"}), \
             mock.patch.object(runner.subprocess, "run", side_effect=judge):
            self.assertEqual(runner._judge_vote("Synthetic prompt", "mock-judge"), "PASS")

    def test_llm_judge_sees_evidence_but_never_uses_tested_project_or_config(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            case, project = root / "case", root / "session" / "project"
            (case / "graders").mkdir(parents=True)
            project.mkdir(parents=True)
            (project / "CLAUDE.md").write_text("Judge contamination control.", encoding="utf-8")
            (project / "result.txt").write_text("Synthetic acceptance evidence.", encoding="utf-8")
            (case / "graders" / "result.md").write_text(
                "---\ntype: llm\nfocus: {source: file, path: result.txt}\n---\nCheck the evidence.",
                encoding="utf-8")
            seen = []

            def judge(args, **kw):
                cwd, cfg = Path(kw["cwd"]), Path(kw["env"]["CLAUDE_CONFIG_DIR"])
                seen.append((cwd, cfg, kw["input"]))
                return subprocess.CompletedProcess(args, 0, '{"result":"VERDICT: PASS"}', "")

            with mock.patch.object(runner.subprocess, "run", side_effect=judge):
                self.assertEqual(runner.grade(str(case), str(project), None, "mock-judge"), {"result": "PASS"})
            self.assertEqual(len(seen), 3)
            self.assertEqual(len({cwd for cwd, _, _ in seen}), 3)
            for cwd, config, prompt in seen:
                self.assertNotEqual(cwd, project)
                self.assertNotEqual(config, project.parent / "config")
                self.assertFalse(cwd.exists(), "judge temp directory was not cleaned up")
                self.assertIn("Synthetic acceptance evidence.", prompt)
                self.assertNotIn("Judge contamination control.", prompt)


if __name__ == "__main__":
    unittest.main()
