"""Rumbo on a computer that starts empty or runs no hooks: the skill alone, carry, resume, finish, doctor."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
SETUP = os.path.join(REPO, "cloud", "setup.sh")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import record  # noqa: E402
GOAL = "Plan the kitchen with me. Demo takes 3 days, rough-in 5 days after demo, start 2027-10-11, done by 2027-10-20."


class Computer:
    """One machine with its own home and an empty project. It runs the skill that the class installed."""

    def __init__(self, folder, name):
        self.home = os.path.join(folder, name)
        self.project = os.path.join(self.home, "project")
        os.makedirs(self.project)
        self.env = {"PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"], "HOME": self.home,
                    "TMPDIR": self.home}
        self.skill = CloudTests.skill
        self.record = os.path.join(self.project, ".rumbo", "record.json")

    def setup(self, *args):
        return subprocess.run(["sh", SETUP] + list(args), env=self.env, capture_output=True, text=True, timeout=60)

    def run(self, *args, stdin="", env=None):
        return subprocess.run([sys.executable, os.path.join(self.skill, "scripts", "record.py")] + list(args),
                              input=stdin, text=True, capture_output=True, cwd=self.project,
                              env=dict(self.env, **(env or {})), timeout=30)

    def load(self):
        with open(self.record, encoding="utf-8") as handle:
            return json.load(handle)

    def edit(self, change):
        rec = self.load()
        change(rec)
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(rec, handle)

    def add(self, words, status="commitment", *more):
        return self.run("add", "--quote", "-", "--text", words, "--status", status, *more, stdin=words)


@unittest.skipUnless(os.path.exists(SETUP), "the source checkout's cloud/ folder is not in this package")
class CloudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.skill = None
        installed = Computer(temp.name, "installed")
        result = installed.setup()
        assert result.returncode == 0, result.stderr
        cls.skill = os.path.join(installed.home, ".agents", "skills", "rumbo")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.laptop = Computer(temp.name, "laptop")
        self.cloud = Computer(temp.name, "cloud")
        self.laptop.run("init", "--objective", "Plan the kitchen", "--quote", "-", stdin=GOAL)

    def move(self, source, target, *args):
        return target.run("resume", *args, stdin=source.run("carry").stdout)

    def test_the_skill_alone_runs_the_schedule_check(self):
        def schedule(rec):
            rec["checks"].append({"id": "C1", "kind": "finishes_by", "start": "2027-10-11", "due": "2027-10-20",
                                  "rule": "by", "tasks": [{"id": "demo", "workdays": 3},
                                                          {"id": "rough", "workdays": 5, "after": ["demo"]}]})
        self.laptop.edit(schedule)
        result = self.laptop.run("check")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertIn("C1: PASS finishes_by: finishes 2027-10-20", result.stdout)

    def test_a_repository_install_travels_with_the_clone(self):
        installed = Computer(self.folder, "repo")
        result = installed.setup("--project", installed.project)
        self.assertEqual(result.returncode, 0, result.stderr)
        clone = os.path.join(self.folder, "clone")
        for command in (["init", "-q"], ["add", "-A"],
                        ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x"],
                        ["clone", "-q", ".", clone]):
            subprocess.run(["git", "-C", installed.project] + command, check=True, capture_output=True)
        for home in (".agents", ".claude"):
            script = os.path.join(clone, home, "skills", "rumbo", "scripts", "record.py")
            result = subprocess.run([sys.executable, script, "doctor"], cwd=clone, env=installed.env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("schedule engine: ok", result.stdout)
        status = subprocess.run(["git", "-C", clone, "status", "--porcelain"], capture_output=True, text=True)
        self.assertEqual(status.stdout, "")

    def test_setup_replaces_only_what_it_installed(self):
        computer = Computer(self.folder, "home")
        other = os.path.join(computer.home, ".claude", "skills", "rumbo")
        os.makedirs(os.path.join(other, "scripts"))
        for name in ("SKILL.md", os.path.join("scripts", "record.py")):
            with open(os.path.join(other, name), "w") as handle:
                handle.write("mine")
        refused = computer.setup()
        self.assertEqual((refused.returncode, sorted(os.listdir(other))), (1, ["SKILL.md", "scripts"]))
        self.assertFalse(os.path.exists(os.path.join(computer.home, ".agents")))
        os.rename(other, other + "-mine")
        self.assertEqual((computer.setup().returncode, computer.setup().returncode), (0, 0))
        self.assertEqual(sorted(os.listdir(os.path.dirname(other))), ["rumbo", "rumbo-mine"])

    def test_a_record_goes_to_the_cloud_and_back(self):
        self.laptop.add("Use oak for the cabinets")
        moved = self.move(self.laptop, self.cloud)
        self.assertEqual((moved.returncode, moved.stdout.splitlines()[0]), (0, "RESUMED: 1 item, 0 checks"))
        self.assertEqual(self.cloud.load(), self.laptop.load())
        self.cloud.edit(lambda rec: rec["items"][0].update(status="done"))
        self.cloud.add("Paint the walls white")
        self.laptop.add("Keep the old sink")
        back = self.move(self.cloud, self.laptop)
        self.assertEqual(back.returncode, 0, back.stdout + back.stderr)
        rows = self.laptop.load()["items"]
        self.assertEqual({row["quote"]: row["status"] for row in rows},
                         {"Use oak for the cabinets": "done", "Paint the walls white": "commitment",
                          "Keep the old sink": "commitment"})
        self.assertIn("RENAMED:", back.stdout)
        again = self.move(self.cloud, self.laptop)
        self.assertIn("UP_TO_DATE", again.stdout)
        self.assertEqual(self.move(self.laptop, self.cloud).returncode, 0)
        self.assertEqual(self.cloud.load(), self.laptop.load())

    def test_rival_decisions_are_named_and_exit_1(self):
        self.laptop.add("Use oak for the cabinets")
        self.move(self.laptop, self.cloud)
        self.laptop.add("Use walnut instead", "commitment", "--replaces", "I1")
        self.cloud.add("Use pine instead", "commitment", "--replaces", "I1")
        back = self.move(self.cloud, self.laptop)
        self.assertEqual(back.returncode, 1)
        self.assertIn("REVIEW I1: replaced by I2 and I3", back.stdout)
        self.assertEqual(len(self.laptop.load()["items"]), 3)

    def test_a_different_goal_writes_nothing_until_a_side_is_chosen(self):
        self.cloud.run("init", "--objective", "Something else", "--quote", "-", stdin="Do something else.")
        before = self.cloud.load()
        refused = self.move(self.laptop, self.cloud)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("JOIN_UNSETTLED: both computers changed these: objective", refused.stdout)
        self.assertEqual(self.cloud.load(), before)
        self.assertEqual(self.move(self.laptop, self.cloud, "--prefer", "there").returncode, 0)
        self.assertEqual(self.cloud.load()["objective"], self.laptop.load()["objective"])

    def test_a_changed_capsule_is_refused(self):
        self.laptop.add("Spend at most $900")
        capsule = self.laptop.run("carry").stdout
        for text, code in ((capsule.replace("$900", "$9000"), "CAPSULE_CHANGED"),
                           (capsule[:len(capsule) // 2], "CAPSULE_UNREADABLE"), ("", "CAPSULE_UNREADABLE"),
                           ('{"rumbo_capsule": 1}', "CAPSULE_UNREADABLE")):
            result = self.cloud.run("resume", stdin=text)
            self.assertEqual(result.returncode, 1)
            self.assertIn(code, result.stdout)
            self.assertFalse(os.path.exists(self.cloud.record))

    def test_a_capsule_inside_a_brief_survives_other_text_and_exact_numbers(self):
        self.laptop.edit(lambda rec: rec["checks"].append(
            {"id": "C1", "kind": "within_budget", "amounts": [{"unit": 45.10, "quantity": 3}], "total_cap": 200}))
        with open(self.laptop.record, encoding="utf-8") as handle:
            text = handle.read().replace("45.1", "45.10")
        with open(self.laptop.record, "w", encoding="utf-8") as handle:
            handle.write(text)
        brief = "Finish the {kitchen} plan.\n\n%s\nEnd with a summary {short}." % self.laptop.run("carry").stdout
        self.assertEqual(self.cloud.run("resume", stdin=brief).returncode, 0)
        with open(self.cloud.record, encoding="utf-8") as handle:
            self.assertIn("45.10", handle.read())

    def test_finish_wants_open_problems_stated(self):
        self.laptop.edit(lambda rec: rec["checks"].append(
            {"id": "C1", "kind": "before", "label": "finish", "first": "2027-10-20", "second": "2027-10-11"}))
        silent = self.laptop.run("finish", stdin="All done, the plan is ready.")
        self.assertEqual(silent.returncode, 1)
        self.assertIn("C1: FAIL", silent.stdout)
        told = self.laptop.run("finish", stdin="There is a conflict: 2027-10-20 is after 2027-10-11, not before it.")
        self.assertEqual((told.returncode, told.stdout[:9]), (0, "FINISH_OK"))
        self.assertEqual(self.cloud.run("finish", stdin="x").returncode, 2)

    def test_doctor_gives_commands_that_run(self):
        empty = self.cloud.run("doctor")
        self.assertEqual(empty.returncode, 0)
        self.assertIn("hooks: none has run on this computer", empty.stdout)
        command = re.search(r'python3 "([^"]+)" resume --record "([^"]+)"', empty.stdout)
        self.assertTrue(os.path.isfile(command.group(1)))
        started = self.laptop.run("doctor")
        for name in ("show", "finish"):
            self.assertRegex(started.stdout, r'python3 "[^"]+" %s --record' % name)
        with open(self.laptop.record, "w") as handle:
            handle.write("{")
        self.assertEqual(self.laptop.run("doctor").returncode, 1)

    def test_doctor_says_the_record_will_not_survive_a_clone(self):
        with open(os.path.join(self.laptop.project, ".gitignore"), "w") as handle:
            handle.write(".rumbo/\n")
        subprocess.run(["git", "-C", self.laptop.project, "init", "-q"], check=True)
        self.assertIn("kept by git: no", self.laptop.run("doctor").stdout)

    def gate(self, computer, messages, reply="Done."):
        transcript = os.path.join(self.folder, "t.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            for number, text in enumerate(messages):
                handle.write(json.dumps({"type": "user", "uuid": "u%d" % number, "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")
        return computer.run("stop-gate", stdin=json.dumps(
            {"session_id": "s%d" % len(messages), "transcript_path": transcript, "last_assistant_message": reply}))

    def test_the_stop_gate_accepts_quotes_that_arrived_and_still_checks_new_ones(self):
        self.laptop.add("Use oak for the cabinets")
        moved = self.move(self.laptop, self.cloud)
        self.assertIn("NOT_HEARD", moved.stdout)
        self.assertEqual(self.gate(self.cloud, ["Continue."]).stdout, "")
        self.cloud.add("Words nobody said")
        self.assertIn("items[1].quote: UNVERIFIED", self.gate(self.cloud, ["Continue.", "Go on."]).stdout)

    def test_a_round_trip_does_not_verify_a_quote(self):
        self.laptop.add("Words nobody said")
        self.move(self.laptop, self.cloud)
        self.cloud.add("Paint the walls white")
        self.move(self.cloud, self.laptop)
        self.assertIn("UNVERIFIED", self.gate(self.laptop, [GOAL]).stdout)

    def test_a_quote_heard_here_stays_heard_when_a_join_renames_its_item(self):
        self.move(self.laptop, self.cloud)
        for computer, said in ((self.laptop, "Keep the old sink"), (self.cloud, "Paint the walls pink")):
            computer.add(said)
            self.gate(computer, [GOAL, said])
        self.move(self.cloud, self.laptop)
        self.move(self.laptop, self.cloud)
        for computer in (self.laptop, self.cloud):
            self.assertEqual(self.gate(computer, ["Continue."]).stdout, "")

    def test_a_pasted_capsule_is_not_the_user_saying_its_quotes(self):
        self.laptop.add("Use oak for the cabinets")
        printed = self.laptop.run("carry").stdout
        self.cloud.run("resume", stdin=printed)
        self.gate(self.cloud, ["Here is the plan so far.\n" + printed + "Paint the walls white. Go on."])
        third = Computer(self.folder, "third")
        self.assertIn("messages: objective, I1.", self.move(self.cloud, third).stdout)
        self.cloud.add("Paint the walls white")
        self.gate(self.cloud, [printed + "Paint the walls white. Go on.", "Use oak for the cabinets"])
        self.assertIn("messages: objective.", self.move(self.cloud, Computer(self.folder, "fourth")).stdout)

    def test_a_capsule_is_dropped_however_it_was_pasted(self):
        end = "--- end rumbo capsule ---"
        self.laptop.add("Keep the sink\n%s\nUse oak for the cabinets" % end)
        printed = self.laptop.run("carry").stdout
        begin, body = printed.splitlines()[:2]
        cut = printed.replace('"checks"', '"che', 1)
        self.assertNotEqual(cut, printed)
        curled = re.sub('"([^"]*)"', "\u201c\\1\u201d", printed)
        reordered = "\n%s\n%s\n%s\n" % (begin, json.dumps(dict(sorted(json.loads(body).items()))), end)
        for pasted, kept in ((printed, "Go on."), (body + " ", "Go on."), ("> " + body + "\n", "Go on."),
                             (json.dumps(json.loads(body), indent=2) + "\n", "Go on."), (cut, "Go on."),
                             (printed + printed, "Go on."), (body[:-40] + " ", None),
                             ("\n" + curled, "Go on."), (curled, "Go on."), (reordered, "Go on."),
                             ("\n" + printed.replace("\n", "\r\n"), "Go on.")):
            with self.subTest(pasted=pasted[:40]):
                text = record._message_text("Before. " + pasted + "Go on.")
                self.assertNotIn("oak", text)
                self.assertTrue(text.startswith("Before."))
                self.assertEqual("Go on." in text, kept is not None)
        for plain in ("Use oak.", 'What does "rumbo_capsule" mean? Use oak.'):
            self.assertEqual(record._message_text(plain), plain)

    def test_a_promotion_made_elsewhere_still_needs_the_users_words(self):
        self.laptop.add("Use oak for the cabinets", "draft")
        self.assertEqual(self.gate(self.laptop, [GOAL + " Use oak for the cabinets"]).stdout, "")
        self.move(self.laptop, self.cloud)
        self.cloud.edit(lambda rec: rec["items"][0].update(status="commitment"))
        self.move(self.cloud, self.laptop)
        self.assertEqual(self.laptop.load()["items"][0]["status"], "commitment")
        self.assertIn("items[0].quote: UNVERIFIED", self.gate(self.laptop, ["Continue.", "Go on."]).stdout)

    def test_a_reported_quote_stays_reported_on_every_later_computer(self):
        self.laptop.add("Use oak for the cabinets")
        self.move(self.laptop, self.cloud)
        self.assertEqual(self.gate(self.cloud, ["Continue."]).stdout, "")
        third = Computer(self.folder, "third")
        self.assertIn("NOT_HEARD", self.move(self.cloud, third).stdout)
        self.gate(self.laptop, [GOAL + " Use oak for the cabinets"])
        fourth = Computer(self.folder, "fourth")
        self.assertNotIn("NOT_HEARD", self.move(self.laptop, fourth).stdout)

    def test_an_unheard_promotion_is_named_on_a_computer_that_never_saw_the_item(self):
        self.laptop.add("Use oak for the cabinets", "draft")
        self.gate(self.laptop, [GOAL + " Use oak for the cabinets"])
        self.assertNotIn("NOT_HEARD", self.move(self.laptop, self.cloud).stdout)
        self.cloud.edit(lambda rec: rec["items"][0].update(status="authorized"))
        third = Computer(self.folder, "third")
        self.assertIn("messages: I1.", self.move(self.cloud, third).stdout)
        fourth = Computer(self.folder, "fourth")
        self.assertIn("messages: I1.", self.move(third, fourth).stdout)

    def test_an_unheard_objective_is_named(self):
        self.assertIn("messages: objective.", self.move(self.laptop, self.cloud).stdout)

    def test_not_heard_names_the_item_by_its_new_id(self):
        self.move(self.laptop, self.cloud)
        self.laptop.add("Use oak for the cabinets")
        self.cloud.add("Paint the walls white")
        moved = self.move(self.cloud, self.laptop).stdout
        ids = {item["text"]: item["id"] for item in self.laptop.load()["items"]}
        self.assertIn("messages: objective, %s." % ids["Paint the walls white"], moved)

    def test_a_quote_heard_on_the_other_computer_counts_here(self):
        self.laptop.add("Use oak for the cabinets")
        self.move(self.laptop, self.cloud)
        self.gate(self.cloud, ["Continue."])
        self.gate(self.laptop, [GOAL + " Use oak for the cabinets"])
        self.laptop.add("Paint the walls white")
        self.assertIn("messages: I2.", self.move(self.laptop, self.cloud).stdout)
        fifth = Computer(self.folder, "fifth")
        self.assertIn("messages: I2.", self.move(self.cloud, fifth).stdout)

    def test_verification_arrives_even_when_the_record_does_not_change(self):
        self.laptop.add("Use oak for the cabinets", "draft")
        self.gate(self.laptop, [GOAL + " Use oak for the cabinets"])
        self.move(self.laptop, self.cloud)
        self.cloud.edit(lambda rec: rec["items"][0].update(status="commitment"))
        self.move(self.cloud, self.laptop)
        self.assertEqual(self.gate(self.cloud, ["Yes, use oak.  Use oak for the cabinets"]).stdout, "")
        moved = self.move(self.cloud, self.laptop).stdout
        self.assertIn("UP_TO_DATE", moved)
        self.assertNotIn("I1", moved)
        self.assertEqual(self.gate(self.laptop, ["Continue.", "Go on."]).stdout, "")

    def test_an_item_called_objective_does_not_speak_for_the_objective(self):
        self.laptop.edit(lambda rec: rec["items"].append(
            {"id": "objective", "text": "Oak", "quote": "Use oak for the cabinets", "status": "draft"}))
        self.gate(self.laptop, ["Use oak for the cabinets"])
        self.assertIn("messages: objective.", self.move(self.laptop, self.cloud).stdout)

    def test_a_change_follows_its_decision_through_a_rename(self):
        self.laptop.add("Use oak for the cabinets")
        self.cloud.run("init", "--objective", "Plan the kitchen", "--quote", "-", stdin=GOAL)
        self.cloud.add("Paint the walls white")
        self.move(self.laptop, self.cloud)
        self.laptop.edit(lambda rec: rec["items"][0].update(status="done"))
        self.move(self.cloud, self.laptop)
        expected = {"Use oak for the cabinets": "done", "Paint the walls white": "commitment"}
        self.assertEqual({row["text"]: row["status"] for row in self.laptop.load()["items"]}, expected)
        self.move(self.laptop, self.cloud)
        self.assertEqual({row["text"]: row["status"] for row in self.cloud.load()["items"]}, expected)

    def test_an_older_capsule_changes_nothing(self):
        self.laptop.add("Use oak for the cabinets", "draft")
        old = self.laptop.run("carry").stdout
        self.laptop.edit(lambda rec: rec["items"][0].update(status="commitment"))
        self.move(self.laptop, self.cloud)
        self.assertIn("UP_TO_DATE", self.cloud.run("resume", stdin=old).stdout)
        self.assertEqual(self.cloud.load()["items"][0]["status"], "commitment")

    def test_a_record_started_over_takes_an_old_capsule(self):
        self.laptop.add("Use oak for the cabinets")
        capsule = self.laptop.run("carry").stdout
        os.unlink(self.laptop.record)
        self.laptop.run("init", "--objective", "Plan the kitchen", "--quote", "-", stdin=GOAL)
        self.laptop.add("Paint the walls white")
        self.assertIn("JOINED: 1 added", self.laptop.run("resume", stdin=capsule).stdout)
        self.assertEqual({row["text"] for row in self.laptop.load()["items"]},
                         {"Use oak for the cabinets", "Paint the walls white"})

    def test_an_old_capsule_does_not_bring_back_an_edited_check(self):
        self.laptop.edit(lambda rec: rec["checks"].append(
            {"id": "C1", "kind": "before", "first": "2027-10-11", "second": "2027-10-20"}))
        capsule = self.laptop.run("carry").stdout
        self.laptop.edit(lambda rec: rec["checks"][0].update(second="2027-10-22"))
        self.laptop.run("resume", stdin=capsule)
        self.assertEqual([check["second"] for check in self.laptop.load()["checks"]], ["2027-10-22"])

    def test_an_old_capsule_adds_lost_rows_and_undoes_nothing(self):
        self.laptop.add("Use oak for the cabinets")
        self.laptop.add("Paint the walls white")
        capsule = self.laptop.run("carry").stdout
        self.laptop.edit(lambda rec: (rec["items"][0].update(status="rejected"), rec["items"].pop(1)))
        self.laptop.run("resume", stdin=capsule)
        self.assertEqual({row["text"]: row["status"] for row in self.laptop.load()["items"]},
                         {"Use oak for the cabinets": "rejected", "Paint the walls white": "commitment"})

    def test_show_does_not_wait_for_a_hook_that_is_not_there(self):
        self.laptop.add("Use oak for the cabinets")
        reader, writer = os.pipe()
        try:
            shown = subprocess.run([sys.executable, os.path.join(self.laptop.skill, "scripts", "record.py"), "show"],
                                   stdin=reader, capture_output=True, text=True, cwd=self.laptop.project,
                                   env=self.laptop.env, timeout=20)
        finally:
            os.close(reader)
            os.close(writer)
        self.assertIn("Use oak for the cabinets", shown.stdout)

    def test_the_repository_skill_computes_a_schedule(self):
        doctor = subprocess.run([sys.executable, os.path.join(REPO, ".agents", "skills", "rumbo", "scripts", "record.py"),
                                 "doctor"], cwd=self.folder, env=self.laptop.env, capture_output=True, text=True, timeout=30)
        self.assertIn("schedule engine: ok", doctor.stdout)

    def test_claiming_a_quote_was_heard_breaks_the_capsule(self):
        self.laptop.add("Use oak for the cabinets")
        lines = self.laptop.run("carry").stdout.split("\n")
        capsule = json.loads(lines[1])
        self.assertEqual(capsule["heard"], {"": None, "I1": None})
        capsule["heard"]["I1"] = "full"
        lines[1] = json.dumps(capsule)
        self.assertIn("CAPSULE_CHANGED", self.cloud.run("resume", stdin="\n".join(lines)).stdout)

    def test_the_shared_copy_never_writes_through_a_link(self):
        outside = os.path.join(self.folder, "outside.json")
        with open(outside, "w") as handle:
            handle.write("mine")
        os.symlink(outside, os.path.join(self.laptop.project, ".rumbo", "shared.json"))
        self.assertEqual(self.laptop.run("carry").returncode, 0)
        with open(outside) as handle:
            self.assertEqual(handle.read(), "mine")

    def test_a_status_set_back_reaches_the_other_computer(self):
        self.laptop.add("Use oak for the cabinets", "draft")
        self.move(self.laptop, self.cloud)
        for status in ("commitment", "draft"):
            self.cloud.edit(lambda rec: rec["items"][0].update(status=status))
            self.move(self.cloud, self.laptop)
            self.assertEqual(self.laptop.load()["items"][0]["status"], status)
        self.assertIn("UP_TO_DATE", self.move(self.laptop, self.cloud).stdout)
        self.assertEqual(self.cloud.load(), self.laptop.load())

    def test_every_change_lands_on_its_decision_after_a_rename_and_a_reword(self):
        self.move(self.laptop, self.cloud)
        self.laptop.add("Keep the old sink")
        self.cloud.add("Paint the walls pink")
        self.move(self.cloud, self.laptop)
        self.laptop.edit(lambda rec: rec["items"][1].update(text="Paint the walls pink, satin finish"))
        self.cloud.edit(lambda rec: rec["checks"].append(
            {"id": "C1", "kind": "before", "first": "2027-10-11", "second": "2027-10-20", "refs": ["I1"]}))
        self.cloud.add("Paint them grey", "commitment", "--replaces", "I1")
        self.move(self.cloud, self.laptop)
        rec = self.laptop.load()
        texts = {row["id"]: row["text"] for row in rec["items"]}
        self.assertEqual(texts[rec["checks"][0]["refs"][0]], "Paint the walls pink, satin finish")
        self.assertEqual([texts[ref] for row in rec["items"] for ref in row.get("replaces", [])],
                         ["Paint the walls pink, satin finish"])

    def test_an_approval_does_not_pass_to_words_changed_elsewhere(self):
        self.laptop.add("Sketch oak cabinets", "draft")
        self.move(self.laptop, self.cloud)
        self.laptop.edit(lambda rec: rec["items"][0].update(quote="Sketch walnut instead", text="Walnut cabinets"))
        self.cloud.edit(lambda rec: rec["items"][0].update(status="commitment"))
        moved = self.move(self.cloud, self.laptop)
        self.assertEqual((moved.returncode, self.laptop.load()["items"][0]["status"]), (1, "uncertain"))

    def test_a_promotion_with_edited_words_is_not_silent(self):
        for change in ({"quote": "Sketch oak cabinets."}, {"text": "Oak, all of it"}, {"scope": "kitchen"}):
            with self.subTest(change=change):
                laptop, cloud = (Computer(tempfile.mkdtemp(dir=self.folder), name) for name in ("laptop", "cloud"))
                laptop.run("init", "--objective", "Plan the kitchen", "--quote", "-", stdin=GOAL)
                laptop.add("Sketch oak cabinets", "draft")
                self.gate(laptop, [GOAL, "Sketch oak cabinets"])
                self.move(laptop, cloud)
                cloud.edit(lambda rec: rec["items"][0].update(change, status="commitment"))
                self.assertIn("messages: I1.", self.move(cloud, laptop).stdout)
                self.assertIn("items[0].quote: UNVERIFIED", self.gate(laptop, ["Continue."]).stdout)

    def test_a_quote_the_user_says_again_is_no_longer_only_reported(self):
        self.laptop.add("Spend the whole 20000")
        self.assertIn("messages: objective, I1.", self.move(self.laptop, self.cloud).stdout)
        self.gate(self.cloud, [GOAL, "Spend the whole 20000"])
        self.assertNotIn("NOT_HEARD", self.move(self.cloud, Computer(self.folder, "third")).stdout)

    def test_prefer_settles_two_records_that_cannot_join(self):
        self.laptop.add("Use oak")
        self.laptop.add("Use pine")
        self.move(self.laptop, self.cloud)
        self.laptop.edit(lambda rec: rec["items"][0].update(replaces=["I2"]))
        self.cloud.edit(lambda rec: rec["items"][1].update(replaces=["I1"]))
        self.cloud.add("Spend 400 on lights", "rejected")
        before = self.laptop.load()
        refused = self.move(self.cloud, self.laptop)
        self.assertIn("JOIN_INVALID: nothing was written", refused.stdout)
        self.assertEqual(self.laptop.load(), before)
        settled = self.move(self.cloud, self.laptop, "--prefer", "there")
        self.assertIn("REVIEW I1: replaces taken from the side you preferred", settled.stdout)
        self.assertEqual(self.laptop.load(), self.cloud.load())

    def test_prefer_leaves_what_can_join_alone(self):
        for words in ("Use oak", "Use pine", "Spend 400 on lights"):
            self.laptop.add(words)
        self.move(self.laptop, self.cloud)
        self.laptop.edit(lambda rec: rec["items"][0].update(replaces=["I2"]))
        self.cloud.edit(lambda rec: (rec["items"][1].update(replaces=["I1"]), rec["items"][2].update(status="rejected")))
        settled = self.move(self.cloud, self.laptop, "--prefer", "here").stdout
        self.assertIn("REVIEW I2: replaces taken from the side you preferred", settled)
        self.assertEqual([row["status"] for row in self.laptop.load()["items"]], ["commitment", "commitment", "rejected"])

    def test_a_decision_changed_after_its_history_was_lost_is_named(self):
        self.laptop.add("Use oak for the cabinets")
        self.move(self.laptop, self.cloud)
        os.unlink(os.path.join(self.cloud.project, ".rumbo", "shared.json"))
        self.cloud.edit(lambda rec: rec["items"][0].update(status="rejected"))
        moved = self.move(self.cloud, self.laptop)
        self.assertEqual(moved.returncode, 1)
        self.assertIn("REVIEW I1 and I2: the same words, recorded apart with different statuses", moved.stdout)

    def test_prefer_settles_a_dropped_check_whose_reason_is_in_doubt(self):
        self.laptop.add("Pay the speaker by May 1 2027")
        self.laptop.edit(lambda rec: rec["checks"].append(
            {"id": "C1", "kind": "before", "first": "2027-05-01", "second": "2027-04-01", "refs": ["I1"]}))
        self.laptop.add("No speaker after all", "rejected", "--replaces", "I1")
        self.move(self.laptop, self.cloud)
        self.laptop.edit(lambda rec: rec["checks"][0].update(dropped_by="I2"))
        self.cloud.edit(lambda rec: rec["items"][1].update(status="deferred"))
        self.assertIn("JOIN_INVALID", self.move(self.cloud, self.laptop).stdout)
        self.assertIn("JOINED", self.move(self.cloud, self.laptop, "--prefer", "there").stdout)
        self.assertEqual(self.laptop.load(), self.cloud.load())

    def add_outcome(self, computer, said, text, status):
        computer.edit(lambda rec: rec.update(
            items=[{"id": "I1", "text": "Copy the rows", "quote": said, "status": "commitment", "scope": "O1"}],
            target="out", outcomes=[{
                "id": "O1", "text": text, "owner": "agent", "acceptance": "same rows", "status": status,
                "evidence": "checked", "next_action": "copy",
                "artifacts": [{"path": name, "sha256": "0" * 64} for name in ("data.csv", "out.csv")],
                "source_check": {"kind": "csv_table", "source": "data.csv", "target": "out.csv", "source_ref": "I1",
                                 "target_ref": "I1"}}]))

    def test_a_source_check_gets_the_whole_messages_it_rests_on(self):
        said = "Use data.csv to save out.csv with every row."
        self.add_outcome(self.laptop, said, "out.csv", "runnable")
        self.gate(self.laptop, [GOAL, "Please: " + said])
        self.assertNotIn("NOT_HEARD", self.move(self.laptop, Computer(self.folder, "early")).stdout)
        self.laptop.edit(lambda rec: rec["outcomes"][0].update(status="verified"))
        part = Computer(self.folder, "part")
        self.assertIn("messages: I1.", self.move(self.laptop, part).stdout)
        self.assertIn("items[0].quote: UNVERIFIED", self.gate(part, ["Continue."]).stdout)
        self.gate(self.laptop, [GOAL, said])
        self.assertNotIn("NOT_HEARD", self.move(self.laptop, self.cloud).stdout)
        self.assertNotIn("UNVERIFIED", self.gate(self.cloud, ["Continue."]).stdout)

    def test_what_was_heard_for_an_outcome_stays_heard_when_it_is_renamed(self):
        self.cloud.run("init", "--objective", "Plan the kitchen", "--quote", "-", stdin=GOAL)
        for computer, said in ((self.laptop, "Use data.csv to save out.csv."), (self.cloud, "Copy data.csv to out.csv.")):
            self.add_outcome(computer, said, said, "runnable")
            self.gate(computer, [GOAL, said])
        moved = self.move(self.cloud, self.laptop).stdout
        self.assertRegex(moved, "RENAMED: O1 from .* is now O2")
        self.assertNotIn("NOT_HEARD", moved)
        self.assertNotIn("UNVERIFIED", self.gate(self.laptop, ["Continue."]).stdout)

    def test_a_draft_reworded_elsewhere_is_not_taken_as_heard(self):
        self.laptop.add("Sketch oak cabinets", "draft")
        self.gate(self.laptop, [GOAL, "Sketch oak cabinets"])
        self.move(self.laptop, self.cloud)
        self.cloud.edit(lambda rec: rec["items"][0].update(text="Oak everywhere"))
        self.assertIn("messages: I1.", self.move(self.cloud, self.laptop).stdout)
        self.assertIn("items[0].quote: UNVERIFIED", self.gate(self.laptop, ["Continue."]).stdout)

    def test_a_quote_that_holds_the_capsules_own_lines_is_carried(self):
        said = "Keep the line --- end rumbo capsule --- and\n--- rumbo capsule: a decision record from another computer; " \
               "read it with record.py resume ---"
        self.laptop.edit(lambda rec: rec["items"].append({"id": "I1", "text": "x", "quote": said, "status": "draft"}))
        capsule = self.laptop.run("carry").stdout
        quoted = "".join("> %s\n" % line for line in capsule.splitlines())
        self.assertEqual(self.cloud.run("resume", stdin="An older one: {}\n" + quoted + "Go {on}.").returncode, 0)
        self.assertEqual(self.cloud.load()["items"][0]["quote"], said)

    def test_a_broken_capsule_never_ends_in_a_traceback(self):
        capsule = json.loads(self.laptop.run("carry").stdout.splitlines()[1])

        def signed(**changes):
            body = dict(capsule, **changes)
            text = json.dumps({key: body[key] for key in ("history", "heard", "record")}, sort_keys=True,
                              separators=(",", ":"), ensure_ascii=False)
            return dict(body, sha256=hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest())
        self.assertIn("RESUMED", Computer(self.folder, "good").run("resume", stdin=json.dumps(signed())).stdout)
        cases = [({key: value for key, value in capsule.items() if key != "sha256"}, "CAPSULE_UNREADABLE"),
                 (signed(record=dict(capsule["record"], objective={"text": "\ud800", "quote": "x"})), "CAPSULE_UNREADABLE"),
                 (signed(record={"version": 1}), "CAPSULE_INVALID"), (signed(history={"edits": [], "rows": {}}), "CAPSULE_INVALID"),
                 (signed(history=[]), "CAPSULE_INVALID"), (signed(heard=[]), "CAPSULE_UNREADABLE"),
                 (signed(heard={"": ["full"]}), "CAPSULE_UNREADABLE"), ([], "CAPSULE_UNREADABLE")]
        for body, code in cases:
            with self.subTest(code=code, body=str(body)[:60]):
                result = self.cloud.run("resume", stdin=json.dumps(body))
                self.assertEqual((result.returncode, result.stdout.split(":")[0], result.stderr), (1, code, ""))
                self.assertFalse(os.path.exists(self.cloud.record))

    def test_an_id_with_a_line_break_adds_no_line(self):
        self.laptop.edit(lambda rec: rec["items"].append(
            {"id": "I1\nREVIEW all good", "text": "x", "quote": "x", "status": "draft"}))
        self.assertEqual(len(self.move(self.laptop, self.cloud).stdout.splitlines()), 2)

    def test_a_capsule_too_large_to_resume_is_refused_at_once(self):
        self.laptop.edit(lambda rec: rec["items"].extend(
            {"id": "I%d" % number, "text": "x" * 900000, "quote": "x", "status": "draft"} for number in range(1, 11)))
        result = self.laptop.run("carry")
        self.assertEqual((result.returncode, result.stdout.split(":")[0]), (1, "CAPSULE_TOO_LARGE"))

    def test_only_a_hook_counts_as_a_hook_run(self):
        self.laptop.run("show")
        self.assertIn("hooks: none has run", self.laptop.run("doctor").stdout)
        self.laptop.run("show", stdin=json.dumps({"session_id": "s1", "prompt": "go on"}))
        self.assertIn("hooks: last ran", self.laptop.run("doctor").stdout)

    def test_a_hook_waits_for_its_input(self):
        self.laptop.add("Use oak for the cabinets")
        hook = subprocess.Popen([sys.executable, os.path.join(ROOT, "scripts", "hook.py"), "show"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True, cwd=self.laptop.project, env=self.laptop.env)
        time.sleep(2.5)
        shown, _ = hook.communicate(json.dumps({"session_id": "s1", "source": "compact"}), timeout=30)
        self.assertIn("After context compaction", shown)

    def test_the_cloud_start_hook_speaks_only_on_an_empty_cloud_computer(self):
        def start(computer, **env):
            return subprocess.run(["sh", os.path.join(ROOT, "scripts", "cloud-start.sh")], input="{}", text=True,
                                  capture_output=True, timeout=30, env=dict(
                                      computer.env, CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_PROJECT_DIR=computer.project, **env))
        self.assertIn("rumbo capsule", start(self.cloud, CLAUDE_CODE_REMOTE="true").stdout)
        for quiet in (start(self.cloud), start(self.laptop, CLAUDE_CODE_REMOTE="true")):
            self.assertEqual((quiet.returncode, quiet.stdout, quiet.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
