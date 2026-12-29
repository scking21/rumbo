# 0.3.106 · A session starts with the whole record

Claude Code plugin 0.3.106, built on 0.3.105. The summary at each message holds 1500 characters. In a project with more decisions than that, the rest was only listed by id under "Not shown", also at the first message of a new session. An agent that did not look them up never learned of them.

**All of it once, then the short one.** The first message of a session now brings the record in up to 5000 characters, which is room for about 100 short decisions. So does the first moment after a compaction, when the agent has lost what it read before. Every later message gets the 1500 characters as before, since the full list is still in the agent's context.

## Measured

Live runs in Claude Code 2.1.358 with Haiku, in a new session on a record of 45 decisions. The task was to write a small server. Four of the decisions apply to it; the summary of 0.3.105 showed one of them only by its id.

| The server follows | 0.3.105 | 0.3.106 |
| --- | --- | --- |
| "Comments are moderated before they show", left out of the short summary | 0 of 10 | 10 of 10 |
| The three others | 30 of 30 | 30 of 30 |

Sonnet followed all four in 6 of 6 runs with 0.3.104 already, because it read the record itself.

In this record the first message costs 2819 characters instead of 2315, once per session. A record that fits in 1500 characters costs nothing more. I checked the four decisions by looking for their traces in the code, not by running the server.

Tests: `rumbo/tests/test_first_summary.py`.

To roll back, return to the 0.3.105 commit on main.
