"""Rumbo on a computer that starts empty or runs no hooks: the skill alone, carry, resume, finish, doctor."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
SETUP = os.path.join(REPO, "cloud", "setup.sh")
GOAL = "Plan the kitchen with me. Demo takes 3 days, rough-in 5 days after demo, start 2027-10-11, done by 2027-10-20."


class Computer:
    """One machine with its own home, holding only the installed skill and an empty project."""

    def __init__(self, folder, name, project_install=False):
        self.home = os.path.join(folder, name)
        self.project = os.path.join(self.home, "project")
        os.makedirs(self.project)
        self.env = {"PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"], "HOME": self.home,
                    "TMPDIR": self.home}
        args = ["--project", self.project] if project_install else []
        self.setup = subprocess.run(["sh", SETUP] + args, env=self.env, capture_output=True, text=True, timeout=60)
        base = self.project if project_install else self.home
        self.skill = os.path.join(base, ".agents", "skills", "rumbo")
        self.record = os.path.join(self.project, ".rumbo", "record.json")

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
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.laptop = Computer(temp.name, "laptop")
        self.cloud = Computer(temp.name, "cloud")
        self.assertEqual(self.laptop.setup.returncode, 0, self.laptop.setup.stderr)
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
        installed = Computer(self.folder, "repo", project_install=True)
        self.assertEqual(installed.setup.returncode, 0, installed.setup.stderr)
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

    def test_setup_leaves_another_skill_of_that_name_alone(self):
        other = os.path.join(self.folder, "home", ".agents", "skills", "rumbo")
        os.makedirs(other)
        with open(os.path.join(other, "SKILL.md"), "w") as handle:
            handle.write("mine")
        result = subprocess.run(["sh", SETUP], env=dict(self.cloud.env, HOME=os.path.join(self.folder, "home")),
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(os.listdir(other), ["SKILL.md"])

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
        self.assertEqual(capsule["heard"], {"objective": None, "items": {"I1": None}})
        capsule["heard"]["items"]["I1"] = "full"
        lines[1] = json.dumps(capsule)
        self.assertIn("CAPSULE_CHANGED", self.cloud.run("resume", stdin="\n".join(lines)).stdout)

    def test_shared_copies_never_follow_a_link_or_remove_other_files(self):
        outside = os.path.join(self.folder, "outside")
        os.makedirs(outside)
        shared = os.path.join(self.laptop.project, ".rumbo", "shared")
        os.symlink(outside, shared)
        capsule = self.cloud.run("init", "--objective", "x", "--quote", "x") and self.cloud.run("carry").stdout
        before = self.laptop.load()
        self.assertEqual(self.laptop.run("carry").returncode, 2)
        self.assertEqual(self.laptop.run("resume", "--prefer", "there", stdin=capsule).returncode, 2)
        self.assertEqual((os.listdir(outside), self.laptop.load()), ([], before))
        os.unlink(shared)
        os.makedirs(shared)
        with open(os.path.join(shared, "notes.json"), "w") as handle:
            handle.write("mine")
        for number in range(18):
            self.laptop.add("Decision %d" % number)
            self.assertEqual(self.laptop.run("carry").returncode, 0)
        kept = os.listdir(shared)
        self.assertIn("notes.json", kept)
        self.assertEqual(len(kept), 17)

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
