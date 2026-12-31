# 0.3.113 · One change, every file

Claude Code plugin 0.3.113, built on 0.3.112. You say in passing that the fee drops to 40 or the server moves to port 9000. The files written earlier are now corrected too, also in a later session.

**Facts are kept.** When a message states facts the work rests on (dates, money, ports, folders, versions), Rumbo quotes them and asks the agent to start a record. Several facts in one sentence become one decision each, so a change replaces only the one it is about.

**A changed fact is recognised.** "The fee drops to 40" names the decision that says 45 dollars.

**The files are named.** When the agent records the change, Rumbo looks through the text files of the project and names those that still have the old wording, with line numbers. It only reads. The agent decides and edits.

## Measured

Live runs in Claude Code 2.1.358. Session one writes three or four files. Session two asks for a new one and mentions two changes. The table counts sessions in which every older file was right afterwards.

| | before | 0.3.113 |
| --- | --- | --- |
| Club weekend, Haiku | 0 of 6 | 10 of 10 |
| Club weekend, Sonnet | 6 of 6 | 10 of 10 |
| Photo server, Haiku | 3 of 6 | 6 of 8 |
| Photo server, Sonnet | 5 of 6 | 8 of 8 |

Before is 0.3.112. In the club weekend the record itself was right in 20 of 20 sessions. The two photo server sessions that were not clean had an old folder left in the service file. I read the photo server files by hand; "8080 is taken" next to the new port counts as right. The photo server was new when I first ran it and showed that ports and folders were missed, so the numbers for it are from after that fix.

Changed facts in single sentences: all 33 are recognised, and 3 of 41 lookalikes are wrong. Before the last corrections it was 7 of 8 on sentences I had not tuned for, with 3 of 13 wrong.

Needless records in 30 sessions with nothing to keep: 2, both Sonnet in the same conversation (3 with 0.3.110).

Tests: `rumbo/tests/test_facts.py`.

To roll back, return to the 0.3.112 commit on main.
