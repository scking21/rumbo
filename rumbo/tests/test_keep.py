"""The project keep: a cloud computer saves its record at each Stop, and the next computer gets it back."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import cloud  # noqa: E402

GOAL = "I'm hosting a dinner for my parents' 40th anniversary on Saturday October 9, 2027."
HEADCOUNT = "It'll be 14 people."
ROOM = "Olive & Ash does a private room at $65 a head"


def clean_env(**more):
    """The environment of a computer with no keep of its own, whatever computer runs these tests."""
    env = {key: value for key, value in os.environ.items()
           if key not in ("CLAUDE_CODE_REMOTE", "RUMBO_KEEP", "RUMBO_KEEP_DIR", "CLAUDE_PROJECT_DIR")}
    env.update(more)
    return env


class Session:
    """One Claude Code session on one computer: its project folder, hook state and transcript."""

    def __init__(self, test, project, keep, name):
        self.test = test
        self.project = project
        self.record = os.path.join(project, ".rumbo", "record.json")
        self.state = os.path.join(test.folder, name + "-state")
        self.transcript = os.path.join(test.folder, name + ".jsonl")
        self.name = name
        os.makedirs(self.state, exist_ok=True)
        open(self.transcript, "w").close()
        self.env = clean_env(CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_PROJECT_DIR=project, RUMBO_STATE_DIR=self.state,
                             HOME=test.folder, **({"RUMBO_KEEP_DIR": keep} if keep else {}))

    def run(self, *args, stdin=""):
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "record.py")] + list(args) + ["--record", self.record],
                              input=stdin, text=True, capture_output=True, cwd=self.project, env=self.env, timeout=60)

    def hook(self, script, payload=None):
        return subprocess.run([os.path.join(SCRIPTS, script)], input=json.dumps(payload or {}), text=True,
                              capture_output=True, cwd=self.project, env=self.env, timeout=60)

    def say(self, *messages):
        with open(self.transcript, "a", encoding="utf-8") as handle:
            for text in messages:
                handle.write(json.dumps({"type": "user", "uuid": "u%f" % time.time(), "origin": {"kind": "human"},
                                         "message": {"role": "user", "content": text}}) + "\n")

    def stop(self, reply="Noted."):
        """The two Stop hooks, as Claude Code runs them at the end of a turn."""
        payload = {"session_id": self.name, "transcript_path": self.transcript, "last_assistant_message": reply}
        gate, keep = self.hook("stop-gate.sh", payload), self.hook("keep.sh", payload)
        self.test.assertEqual((keep.returncode, keep.stdout, keep.stderr), (0, "", ""))
        return gate

    def start(self):
        out = self.hook("cloud-start.sh", {"source": "startup"})
        self.test.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def add(self, words, text, status="commitment"):
        result = self.run("add", "--quote", "-", "--text", text, "--status", status, stdin=words)
        self.test.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def items(self):
        with open(self.record, encoding="utf-8") as handle:
            return sorted(item["text"] for item in json.load(handle)["items"])


class KeepTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.keep = os.path.join(self.folder, "keep")
        self.project = os.path.join(self.folder, "project")
        os.makedirs(self.project)

    def computer(self, name, project=None, keep=True):
        """A new computer: the project folder starts without .rumbo/, as a reclaimed cloud computer's does."""
        project = project or self.project
        shutil.rmtree(os.path.join(project, ".rumbo"), ignore_errors=True)
        return Session(self, project, self.keep if keep else None, name)

    def first_session(self):
        one = self.computer("one")
        self.assertEqual(one.run("init", "--objective", "Anniversary dinner", "--quote", "-", stdin=GOAL).returncode, 0)
        one.add(HEADCOUNT, "14 people")
        one.add(ROOM, "Olive & Ash private room, $65 a head")
        one.say(GOAL, HEADCOUNT + " " + ROOM)
        self.assertEqual(one.stop().stdout, "")
        return one

    def kept(self):
        return sorted(name for name in os.listdir(self.keep) if name.endswith(".capsule")) if os.path.isdir(self.keep) else []

    # ------------------------------------------------------------ where the keep is

    def test_keep_folder_rules(self):
        with tempfile.TemporaryDirectory() as shared, mock.patch.object(cloud, "KEEP_FOLDER", shared):
            self.assertEqual(cloud.keep_dir({"CLAUDE_CODE_REMOTE": "true"}), os.path.join(shared, ".rumbo-keep"))
            self.assertIsNone(cloud.keep_dir({}))
            self.assertIsNone(cloud.keep_dir({"CLAUDE_CODE_REMOTE": "true", "RUMBO_KEEP": "off"}))
            self.assertEqual(cloud.keep_dir({"RUMBO_KEEP_DIR": self.keep}), self.keep)
            self.assertIsNone(cloud.keep_dir({"RUMBO_KEEP_DIR": self.keep, "RUMBO_KEEP": "OFF"}))
        with mock.patch.object(cloud, "KEEP_FOLDER", os.path.join(self.folder, "missing")):
            self.assertIsNone(cloud.keep_dir({"CLAUDE_CODE_REMOTE": "true"}))

    def test_no_keep_writes_nothing_and_says_nothing(self):
        one = self.computer("one", keep=False)
        self.assertEqual(one.run("init", "--objective", "Dinner", "--quote", "-", stdin=GOAL).returncode, 0)
        one.say(GOAL)
        one.stop()
        self.assertFalse(os.path.exists(self.keep))
        self.assertFalse(os.path.exists(os.path.join(self.project, ".rumbo", "keep.json")))
        self.assertEqual(one.start(), "")

    def test_the_off_switch_wins_over_a_named_folder(self):
        one = self.computer("one")
        one.env["RUMBO_KEEP"] = "off"
        self.assertEqual(one.run("init", "--objective", "Dinner", "--quote", "-", stdin=GOAL).returncode, 0)
        one.stop()
        self.assertEqual(self.kept(), [])

    # ------------------------------------------------------------ saving

    def test_a_stop_saves_once_and_an_unchanged_record_is_not_saved_again(self):
        self.first_session()
        names = self.kept()
        self.assertEqual(len(names), 1)
        path = os.path.join(self.keep, names[0])
        before = (os.stat(path).st_mtime_ns, cloud._bytes(path))
        self.assertIn(b'"written_by"', before[1])
        Session(self, self.project, self.keep, "one").stop()
        self.assertEqual((os.stat(path).st_mtime_ns, cloud._bytes(path)), before)

    def test_a_change_is_saved_into_the_same_file(self):
        one = self.first_session()
        one.add("Not Tern House though", "Tern House is out", "rejected")
        one.say("Not Tern House though")
        one.stop()
        self.assertEqual(len(self.kept()), 1)
        two = self.computer("two")
        two.run("restore", "--keep", self.kept()[0])
        self.assertIn("Tern House is out", two.items())

    def test_a_stop_hook_never_blocks_when_the_keep_cannot_be_written(self):
        one = self.computer("one")
        self.assertEqual(one.run("init", "--objective", "Dinner", "--quote", "-", stdin=GOAL).returncode, 0)
        with open(self.keep, "w") as handle:  # a file where the folder should be
            handle.write("not a folder")
        one.stop()  # asserts exit 0 and no output

    # ------------------------------------------------------------ the next computer

    def test_a_new_computer_lists_the_kept_record_and_restores_it(self):
        self.first_session()
        two = self.computer("two")
        said = two.start()
        self.assertIn("Earlier sessions in this project kept these", said)
        self.assertIn('"Anniversary dinner" (2 items, 0 checks', said)
        command = [line.strip() for line in said.splitlines() if " --keep " in line][0]
        name = command.rsplit(" ", 1)[1]
        result = two.run("restore", "--keep", name)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("RESUMED: 2 items", result.stdout)
        self.assertNotIn("NOT_HEARD", result.stdout)  # the first computer's Stop gate heard the user say them
        self.assertEqual(two.items(), ["14 people", "Olive & Ash private room, $65 a head"])
        two.say("Let's lock in the anniversary dinner.")
        self.assertEqual(two.stop().stdout, "")  # quotes said only on the first computer are not called unverified

    def test_the_planning_nudge_points_at_the_kept_record(self):
        self.first_session()
        two = self.computer("two")
        out = two.hook("show.sh", {"session_id": "two", "prompt": "Let's lock in the anniversary dinner for October 9."})
        self.assertIn("rumbo: no decision record yet.", out.stdout)
        self.assertIn("earlier sessions in this project kept a decision record", out.stdout)
        three = self.computer("three", keep=False)
        out = three.hook("show.sh", {"session_id": "three", "prompt": "Let's lock in the anniversary dinner for October 9."})
        self.assertNotIn("kept", out.stdout)

    def test_the_printed_command_works_in_a_shell_without_the_keep_setting(self):
        self.first_session()
        two = self.computer("two")
        said = two.start()
        command = [line.strip() for line in said.splitlines() if " --keep " in line][0]
        shell = dict(two.env)
        del shell["RUMBO_KEEP_DIR"]
        done = subprocess.run(command, shell=True, text=True, capture_output=True, cwd=two.project, env=shell, timeout=60)
        self.assertIn("RESUMED: 2 items", done.stdout, done.stderr)

    def test_the_list_command_shows_the_same_choices(self):
        self.first_session()
        two = self.computer("two")
        listed = two.run("restore")
        self.assertIn("1. \"Anniversary dinner\"", listed.stdout)
        self.assertIn("--keep " + self.kept()[0], listed.stdout)

    def test_a_restored_session_saves_back_to_the_file_it_came_from(self):
        self.first_session()
        two = self.computer("two")
        two.run("restore", "--keep", self.kept()[0])
        two.add("Not Tern House though", "Tern House is out", "rejected")
        two.say("Not Tern House though")
        two.stop()
        self.assertEqual(len(self.kept()), 1)
        three = self.computer("three")
        three.run("restore", "--keep", self.kept()[0])
        self.assertEqual(len(three.items()), 3)

    def test_a_clone_of_the_same_repository_restores_by_itself(self):
        def clone(path):
            os.makedirs(path)
            subprocess.run(["git", "-C", path, "init", "-q"], check=True)
            subprocess.run(["git", "-C", path, "remote", "add", "origin", "https://github.com/Owner/App.git"], check=True)
            return path
        first = clone(os.path.join(self.folder, "laptop-clone"))
        one = self.computer("one", project=first)
        self.assertEqual(one.run("init", "--objective", "Ship the app", "--quote", "-", stdin=GOAL).returncode, 0)
        one.add(HEADCOUNT, "14 people")
        one.say(GOAL, HEADCOUNT)
        one.stop()
        second = clone(os.path.join(self.folder, "cloud-clone"))
        two = self.computer("two", project=second)
        said = two.start()
        self.assertIn("restored this repository's decision record from the project keep", said)
        self.assertEqual(two.items(), ["14 people"])
        other = clone(os.path.join(self.folder, "other-repo"))
        subprocess.run(["git", "-C", other, "remote", "set-url", "origin", "git@github.com:owner/another.git"], check=True)
        self.assertIn("no decision record yet", self.computer("three", project=other).start())

    def test_the_same_repository_by_another_address_is_the_same_project(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            names = []
            for path, url in ((a, "https://github.com/Owner/App.git"), (b, "git@github.com:owner/app")):
                subprocess.run(["git", "-C", path, "init", "-q"], check=True)
                subprocess.run(["git", "-C", path, "remote", "add", "origin", url], check=True)
                names.append(cloud._repository(path))
            self.assertEqual(names, ["owner/app", "owner/app"])

    def test_two_computers_at_once_keep_both_changes(self):
        self.first_session()
        name = self.kept()[0]
        left = Session(self, os.path.join(self.folder, "left"), self.keep, "left")
        right = Session(self, os.path.join(self.folder, "right"), self.keep, "right")
        for side in (left, right):
            os.makedirs(side.project)
            side.run("restore", "--keep", name)
        left.add("Not Tern House though", "Tern House is out", "rejected")
        left.say("Not Tern House though")
        right.add("My aunt is vegan", "Aunt is vegan")
        right.say("My aunt is vegan")
        left.stop()
        right.stop()
        self.assertEqual(self.kept(), [name])
        last = self.computer("last")
        last.run("restore", "--keep", name)
        self.assertEqual(last.items(), ["14 people", "Aunt is vegan", "Olive & Ash private room, $65 a head",
                                        "Tern House is out"])

    def test_rival_changes_keep_both_sides(self):
        self.first_session()
        name = self.kept()[0]
        left = Session(self, os.path.join(self.folder, "left"), self.keep, "left")
        right = Session(self, os.path.join(self.folder, "right"), self.keep, "right")
        for side, words in ((left, "It'll be 16 people."), (right, "It'll be 12 people.")):
            os.makedirs(side.project)
            side.run("restore", "--keep", name)
            with open(side.record, encoding="utf-8") as handle:
                record = json.load(handle)
            record["items"][0].update(text=words[6:-1], quote=words)
            with open(side.record, "w", encoding="utf-8") as handle:
                json.dump(record, handle)
            side.say(words)
        left.stop()
        right.stop()
        self.assertEqual(len(self.kept()), 2)  # the second side is kept beside the first, not over it
        self.assertIn(name, self.kept())

    def test_a_newer_rumbo_that_saved_here_is_named(self):
        self.first_session()
        path = os.path.join(self.keep, self.kept()[0])
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace('"written_by": "%s"' % cloud._version(), '"written_by": "9.9.9"'))
        said = self.computer("two").start()
        self.assertIn("older than the 9.9.9 that saved this project's records", said)

    def test_a_damaged_kept_file_is_left_out(self):
        self.first_session()
        path = os.path.join(self.keep, self.kept()[0])
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace("14 people", "40 people"))
        self.assertIn("no decision record yet", self.computer("two").start())

    def test_restore_takes_only_a_name_from_the_list(self):
        self.first_session()
        two = self.computer("two")
        for bad in ("../record.json", "/etc/passwd", self.kept()[0] + "/x"):
            result = two.run("restore", "--keep", bad)
            self.assertEqual(result.returncode, 1)
            self.assertIn("KEEP_NAME", result.stdout)

    def test_a_start_with_a_record_here_says_nothing(self):
        one = self.first_session()
        self.assertEqual(one.start(), "")


if __name__ == "__main__":
    unittest.main()
