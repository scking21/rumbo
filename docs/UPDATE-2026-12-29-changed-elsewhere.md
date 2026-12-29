# 0.3.103 · A decision changed in another session is pointed out

Claude Code plugin 0.3.103, built on 0.3.102. With two sessions open on one project, a decision you change in the first reaches the record at once. The second session was only shown the new list. Nothing said that a decision it had already worked from was now different, one that was taken out just disappeared, and in a long record the changed one was often under "Not shown".

**Each change is named once.** At your next message in the second session, the agent is told, for example, that I1 is now "Use MySQL" and was "Use Postgres", that I4 was taken out, or that I11 is new, and to check what it already wrote against it. The same goes for a changed objective, for edits you make to the record yourself, and after a compaction.

**What the session changed itself is not repeated.** Its own commands and edits are in its transcript, so they are left out. A subagent works in a transcript of its own, so decisions it recorded are named.

## Measured

| | 0.3.102 | 0.3.103 |
| --- | --- | --- |
| Changes from another session named, with what was there before | 0 of 24 | 24 of 24 |
| The same changes visible anywhere in the summary | 11 of 24 | 11 of 24 |
| The session's own changes wrongly named | 0 of 12 | 0 of 12 |
| Prompt hook | 47 ms | 51 ms |

The record had 40 decisions. The changes were made by a script, not by two live agents. When the record has not changed, nothing is printed.

The change is named at your next message, not while the agent is in the middle of a turn. At most 5 are listed at once, with a count of the rest.

Tests: `rumbo/tests/test_changes.py`.

To roll back, return to the 0.3.102 commit on main.
