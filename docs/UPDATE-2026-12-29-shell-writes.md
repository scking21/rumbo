# 0.3.92 · Files written from the shell are checked too

Claude Code plugin 0.3.92, built on 0.3.91. Rumbo looks at a file before it is written: does it state something you have not decided, does the plan have an open conflict? That look was tied to the Write and Edit tools. Agents in cloud sessions often write files with `cat > plan.md <<EOF` in Bash, and then nothing looked.

**A file written by a command gets the same look.** Before: a plan written through the shell that presented an undecided idea as settled went through in silence. After: it is held once with the same lines a Write would get. This covers `cat` and `tee` with the text in the command. What a script writes by itself is still not seen.

**What you type meanwhile shows at the next command.** Before: 0.3.89 showed it at the next Write or Edit, which a session that works through the shell never makes. After: the next Bash command shows it too, without holding the command.

**It survives a compaction.** Before: a decision you typed in the middle of a turn that was then compacted was seen only at your next message. After: it is shown right after the compaction.

## Measured

| | 0.3.91 | 0.3.92 |
| --- | --- | --- |
| Shell writes that name an undecided item, held | 0 of 6 | 6 of 6 |
| Other commands held | 0 of 6 | 0 of 6 |
| Commands with `cat` or `tee` writing a file in one real cloud session, seen by the write hook | 0 of 40 | 40 of 40 |
| Bash hook with a record, plain command | 7 ms | 5 ms |
| Bash hook, command with a here-document | 8 ms | 34 ms |

The real session is the one that built this version. It made no Write or Edit call at all; another 39 of its 128 commands changed files from inside a Python script, which stays unseen. The 12 commands were written by the author of the hook. Times are medians of 21 runs with a 40 MB transcript.

Tests: `rumbo/tests/test_shell_writes.py`.

To roll back, return to the 0.3.91 commit on main. The record format is unchanged.
