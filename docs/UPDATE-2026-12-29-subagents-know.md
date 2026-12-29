# 0.3.104 · Subagents know what you decided

Claude Code plugin 0.3.104, built on 0.3.103. When the agent hands part of the work to a subagent, that subagent starts with an empty conversation and only the task it was given. Rumbo showed your decisions to the main agent at every message and to a subagent never, so whether it knew them depended on the main agent passing them on.

**Your decisions come along.** A subagent now starts with what you ruled out, what you decided and what is still open, in at most about 2000 characters. It is told not to settle the open ones, and to say so in its answer when its task goes against a decision. In a long record your rulings and the newest decisions come first, and the rest can be looked up.

It uses Claude Code's `SubagentStart` hook, so it works for every kind of subagent, and nothing changes in a project without a record.

## Measured

Live runs in Claude Code 2.1.358 with Sonnet, on a record with "No Redis" and "Mapbox is out". The subagent had to pick a map library, a cache and a database.

| Subagents that picked the Redis you ruled out | 0.3.103 | 0.3.104 |
| --- | --- | --- |
| The task was passed on word for word, without the decisions | 6 of 6 | 0 of 6 |
| The main agent wrote the task itself | 0 of 6 | 0 of 6 |

In the second row the main agent put the decisions into the task each time I looked, so the hook made no difference there. That was a record of 5 decisions; I did not test how well it does this with a long one, where its own summary leaves some out. No subagent picked Mapbox in either version.

The hook takes 35 ms per subagent, and 2 ms in a project without a record.

Tests: `rumbo/tests/test_brief.py`.

To roll back, return to the 0.3.103 commit on main.
