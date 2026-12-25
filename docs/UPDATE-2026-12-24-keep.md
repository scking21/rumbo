# 0.3.83 · The record follows the project between cloud computers

Claude Code plugin 0.3.83, built on 0.3.82. Guide: [Run Rumbo on a cloud computer](CLOUD.md#keep-the-record-between-computers-by-itself).

**Before:** a Claude cloud computer is reclaimed after a while, and the decision record goes with it. The next session started with no record, and only a capsule pasted into its brief by hand brought the decisions back. The one effect of rumbo measured with Opus 5.5, facts said only in chat and asked for in a new session (8 of 8 runs right with rumbo, 0 of 4 without, in 0.3.82), was lost there, because the new session never saw the record.

**After:** a second Stop hook, `keep.sh`, saves the record to a keep, a folder that outlives the computer: `/mnt/project-files/.rumbo-keep` on a Claude cloud computer whose app keeps that project folder, or the folder `RUMBO_KEEP_DIR` names. It saves only when the record changed, and prints nothing. When the next session starts without a record:

- In a clone of a repository, the record of that repository comes back by itself, as `.rumbo/` stays in a checkout on a Mac.
- In a folder that is not a repository, the session start lists the kept records, newest first, each with a `restore` command, and the first planning prompt points at them. The agent restores the one the user's request continues; nothing is restored without that choice, since unrelated tasks can share one folder.

Two sessions that save the same record are joined as `resume` joins. When both changed the same line, the second side goes to a file of its own beside the first, and both are listed. A session on a computer with an older rumbo than the one that saved a record is told so. `RUMBO_KEEP=off` turns the keep off.

**Measured.** Live test with Opus 5.5, a fresh agent for each session, and the record deleted between sessions as a new computer deletes it, on eval cases 25 and 27 (2 runs each per arm, order shuffled):

| | runs fully right | graders passed |
|---|---|---|
| 0.3.82 (record lost) | 0 of 4 | 0 of 10 |
| 0.3.83 (keep) | 4 of 4 | 10 of 10 |

Fisher exact, one sided, p = 0.014. Without the keep every agent asked the user for everything again or wrote a plan of blanks; with it every agent ran the listed `restore` command and wrote the plan from the user's earlier words. A first version printed the `restore` command without the keep folder, and two runs failed because the agent's shell did not have the hook's setting; the command now names the folder, and those two runs were done again. Saving takes 70 to 105 ms on a shared cloud computer when the record changed, beside the Stop gate rather than after it, and about 2 ms when it did not, since the shell script returns before Python starts.

The keep holds the user's exact words, as a capsule does; see [Privacy](../PRIVACY.md).

Tests: `rumbo/tests/test_keep.py` (where the keep is, saving once, the next computer listing and restoring, quotes heard on the first computer staying heard, a repository restoring by itself, two computers at once, rival changes, a damaged file, names that are not from the list, the printed command in another shell, the nudge).
