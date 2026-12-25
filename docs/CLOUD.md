# Run Rumbo on a cloud computer

Cloud computers differ from a laptop in two ways that stopped Rumbo working there: a new session starts from a fresh clone or from an environment's saved files, so the `.rumbo/` folder of an earlier session is not there, and several of them never run a plugin's hooks. The `rumbo` skill needs neither. It is one folder with Python 3.9 scripts, and the agent runs the steps the hooks would.

## Set it up

| Where the agent runs | What to do | What it gets |
| --- | --- | --- |
| Codex Cloud, and dots using a Codex cloud environment | Put the two lines below in the environment's install script, or commit the skill to the repository | The skill |
| Claude Code cloud, one repository | Commit the skill to the repository | The skill |
| Claude Code cloud, project threads, Duet | Add the Rumbo plugin to your claude.ai account under Customize, Plugins | The plugin's skill; hooks in Claude Code cloud sessions |
| Any other computer with a shell | Run the two lines below | The skill |

```sh
git clone --depth 1 https://github.com/scking21/rumbo /tmp/rumbo
sh /tmp/rumbo/cloud/setup.sh
```

To commit the skill to a repository instead, run `sh /tmp/rumbo/cloud/setup.sh --project /path/to/repository`. It adds `.agents/skills/rumbo` for Codex and `.claude/skills/rumbo` for Claude. Run either form again to update.

A Codex cloud environment starts new tasks from its saved files. OpenAI says the repository in them refreshes in the background, but on 2026-12-22 a task got a checkout 26 days old, without the skill. If the skill is missing there, compare `git rev-parse HEAD` with the branch on GitHub. To update the saved files, open Settings, Codex Cloud, Environments, choose Edit from the environment's menu, save, choose Republish, and start a new task ([saved state](https://learn.chatgpt.com/docs/environments/cloud-environments#reuse-and-update-saved-state)).

Rumbo itself writes only to the project's `.rumbo/` folder when nothing else is writable. The two lines above need a writable `/tmp`, which that task did not have; they belong in the install script, or use a folder the task can write to.

Then ask the agent to run `doctor`. It reports the Python version, whether the schedule engine loads, whether a record exists and survives a clone, whether any hook has run, and the exact commands to run next.

## Move a record between computers

`carry` prints the record as text with a SHA-256. Put all of it in the next session's brief. There, `resume` checks the digest and writes the record. When that session ends, it runs `carry` and the first computer runs `resume` on the result.

`resume` joins; it does not overwrite. Every decision keeps a name from when it was first recorded, and every value the name of the edit that wrote it, in `.rumbo/shared.json` and in the capsule. So a change made on one side is taken as it is, and it reaches its own decision whatever that decision is called or says by now.

- Both computers added a decision under the same id: both are kept and one is renamed.
- Both set a different status on one item, or one changed its words and the other its status: it becomes `uncertain`, with a `REVIEW` line. Joining never creates an approval.
- Both replaced the same decision with different ones: both stay, with a `REVIEW` line naming them.
- Both rewrote the same wording, check, outcome or goal: nothing is written until you pass `--prefer here` or `--prefer there`.

The result is the same whichever computer joins first, and joining twice changes nothing. [The tests](../rumbo/tests/test_join.py) check this on 300 generated pairs. In 450 generated histories, two or four computers reword, promote, set back and replace decisions at the same time and swap capsules, old ones too, in any order; every decision ends as the computer that made it left it.

A capsule holds the user's exact words. Keep it in a session's brief or a reply to the user, never in a public place.

## Keep the record between computers by itself

Since 0.3.83 a cloud computer does not need a capsule in a brief. The Stop hook saves the record to a keep: a folder that outlives the computer. On a Claude cloud computer that has the project folder its app keeps between computers (`/mnt/project-files`), the keep is `/mnt/project-files/.rumbo-keep`. Anywhere else, set `RUMBO_KEEP_DIR` to a folder that lasts; `RUMBO_KEEP=off` turns it off.

When the next session starts without a record:

- In a clone of a GitHub style repository, the record of that repository comes back by itself, whatever the clone's path or remote address.
- In a folder that is not a repository, the session start lists the records that earlier sessions here kept, newest first, each with a `restore` command, and the first planning prompt points at them. The agent restores the one the user's request continues. Several unrelated tasks can share one folder, so nothing is restored without that choice.

Each record keeps one file, which later saves update. Two sessions that change it at once are joined as `resume` joins; when both changed the same line, the second side is kept in a file of its own beside the first. A computer that runs an older rumbo than the one that saved a record is told so.

In a live test on 2026-12-24, with a fresh agent per session and the record deleted between sessions as a new computer deletes it, the two chat only eval cases were right in 4 of 4 runs with the keep and 0 of 4 without (Fisher exact, one sided, p = 0.014). Each agent restored the listed record with the printed command. Saving takes 70 to 105 ms when the record changed, beside the Stop gate, and about 2 ms when it did not.

## Keep the installed copy current

A claude.ai account installs the plugin from a zip that its owner uploads, and that copy does not follow this repository. After each push to main whose full check passes, the Verify Rumbo run saves the zip as an artifact named `rumbo-claude-plugin-<version>` (kept 90 days), built by `scripts/package_claude_plugin.py` from the files git tracks under `rumbo/`, with the plugin folder's contents at the top. The same commit gives the same bytes. When a cloud session starts on a computer whose copy is older than the one that saved a kept record, the start hook says so.

## Without hooks

`finish` reads the reply on stdin and exits 1 while it leaves out a conflict or an assumed value, the check the Stop hook makes. It cannot read the transcript, so it does not verify quotes. Quotes that no hook has verified are listed as `NOT_HEARD` wherever the record goes next. Pasting a capsule into a message, as `carry` printed it, does not verify the quotes inside it, and neither does a message that opens with the app's line `Background (from the session that started this one):`. A brief without that line, or a quote copied out of a capsule by hand, cannot be told from the user's own words. A decision that was only a draft on this computer and was promoted on one without hooks is held here until the user's words confirm it.

## What is documented and what is not

Read on 2026-12-22:

- Codex loads skills from a repository's `.agents/skills`, and a cloud environment has an install script. Personal skills are not synced to the cloud, and plugin hooks do not run in cloud tasks ([environments](https://learn.chatgpt.com/docs/environments/cloud-environments.md), [skills](https://learn.chatgpt.com/docs/build-skills.md), [plugins](https://learn.chatgpt.com/docs/plugins.md)).
- Claude Code cloud sessions start from a fresh clone and load plugins and skills from the claude.ai account and skills from the repository ([cloud environments](https://code.claude.com/docs/en/cloud-environments.md)).
- Duet uses the plugins and skills of the claude.ai account ([Get started](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet)). Whether its computer runs a plugin's hooks or scripts is not stated.
- A dot can use a Codex cloud environment you set up ([Computers and apps](https://learn.chatgpt.com/docs/dots/computers-and-apps.md)). Whether its own computer has Python is not stated; `doctor` tells you.

Tested: the setup script, a clone of a repository holding the skill, and records moving both ways, with a separate home folder per computer, and the main commands on a Mac with only the project folder writable. A live Codex Cloud task started and ran Python 3.12, but its old checkout had no skill, so Rumbo has not run there yet.

In Claude Code cloud sessions on 2026-12-23, version 0.3.78 loaded from the claude.ai account on Python 3.13, its start hook ran, and `init`, `add`, `validate`, `check`, `show`, `carry`, `resume`, `doctor` and the setup script worked. A record from a Mac arrived with its date conflict, the edit hook held a write once for it, the Stop hook held a reply that left it out, and the record went back to the Mac with the decision added there. Those sessions ran in this repository, which also has the hooks in its own `.claude/settings.json`, so each message could come from either copy, and some came twice. The prompt hook ran with no record to show.

On 2026-12-24 in a Claude Duet task session, rumbo 0.3.79 from the claude.ai account ran its hooks: the start hook printed the no record note, the prompt hook its nudge, and the edit hook held a write once. The project folder there was the home folder, not a repository, and `/mnt/project-files` existed and was writable.

Not tested: a dot.
